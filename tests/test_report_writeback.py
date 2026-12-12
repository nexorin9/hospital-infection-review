"""T13：未确认拒绝、W1 失败不触发 W2、成功后回执落账与按病例反查。"""

import httpx
import pytest

from infection_review.connectors.hais import EmrReceiptWriter, HaisReportWriter, report_and_writeback
from infection_review.errors import StateError
from infection_review.ledger import db
from infection_review.ledger.queries import chain

PAYLOAD = {"监测月份": "2026-01", "感染诊断": "手术切口感染"}


def _conn(tmp_path):
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "CASE-RW-1", dept="普外科", trigger="人工投递")
    db.set_state_direct(conn, "CASE-RW-1", "待人工复核")
    return conn


def _writers(w1_status=200, w1_body=None):
    w1_calls = []
    w2_calls = []

    def hais_handler(request: httpx.Request) -> httpx.Response:
        w1_calls.append(request)
        return httpx.Response(w1_status, json=w1_body or {"receipt_no": "R-001", "reported_at": "2026-01-03"})

    def emr_handler(request: httpx.Request) -> httpx.Response:
        w2_calls.append(request)
        return httpx.Response(200, json={"ok": True})

    hais = HaisReportWriter(
        base_url="https://hais.invalid", token="t", transport=httpx.MockTransport(hais_handler)
    )
    emr = EmrReceiptWriter(
        base_url="https://emr.invalid", token="t", transport=httpx.MockTransport(emr_handler)
    )
    return hais, emr, w1_calls, w2_calls


def test_unconfirmed_report_rejected(tmp_path, monkeypatch):
    for name in ("HAIS_BASE_URL", "HAIS_API_TOKEN", "EMR_BASE_URL", "EMR_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    conn = _conn(tmp_path)
    hais, emr, w1, w2 = _writers()
    with pytest.raises(StateError, match="拒绝"):
        report_and_writeback(
            conn=conn, case_ref="CASE-RW-1", payload=PAYLOAD, encounter_id="E1",
            case_type="手术切口感染", specimen_date="2026-01-01", confirmed=False,
            writer=hais, receipt_writer=emr,
        )
    assert not w1 and not w2


def test_w1_failure_never_triggers_w2(tmp_path, monkeypatch):
    for name in ("HAIS_BASE_URL", "HAIS_API_TOKEN", "EMR_BASE_URL", "EMR_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    conn = _conn(tmp_path)
    hais, emr, w1, w2 = _writers(w1_status=500)
    result = report_and_writeback(
        conn=conn, case_ref="CASE-RW-1", payload=PAYLOAD, encounter_id="E1",
        case_type="手术切口感染", specimen_date="2026-01-01", confirmed=True,
        writer=hais, receipt_writer=emr,
    )
    assert result["ok"] is False
    assert len(w1) == 3 and not w2  # 5xx 退避重试，但不触发 W2
    assert db.get_case(conn, "CASE-RW-1")["state"] == "上报失败待重试"


def test_success_writes_receipt_and_chain(tmp_path, monkeypatch):
    for name in ("HAIS_BASE_URL", "HAIS_API_TOKEN", "EMR_BASE_URL", "EMR_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    conn = _conn(tmp_path)
    hais, emr, w1, w2 = _writers()
    args = dict(
        conn=conn, case_ref="CASE-RW-1", payload=PAYLOAD, encounter_id="E1",
        case_type="手术切口感染", specimen_date="2026-01-01", confirmed=True,
        writer=hais, receipt_writer=emr,
    )
    result = report_and_writeback(**args)
    assert result["ok"] and result["receipt_no"] == "R-001"
    assert len(w1) == 1 and len(w2) == 1
    assert db.get_case(conn, "CASE-RW-1")["state"] == "已回写"
    report_and_writeback(**args)  # 同幂等键重复提交
    assert len(w1) == 2  # 两次 HTTP 调用
    assert len(db.query_chain(conn, "CASE-RW-1")["receipts"]) == 1  # 但只一条回执
    result_chain = chain(conn, "CASE-RW-1")
    assert result_chain["receipt_count"] == 1 and result_chain["audit_count"] >= 2
