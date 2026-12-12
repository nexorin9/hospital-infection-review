"""T10：LIS 阳性结果读取与轮询建队列。"""

import httpx

from infection_review.connectors.lis import LisResultsAdapter, poll_and_enqueue, poll_positive_results
from infection_review.ledger import db


def test_poll_positive_results_returns_rows(monkeypatch):
    for name in ("LIS_BASE_URL", "LIS_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    rows = [{"specimen_no": "S1", "organism": "金葡菌", "encounter_id": "E1"}]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": rows})

    adapter = LisResultsAdapter(base_url="https://lis.invalid", token="t", transport=httpx.MockTransport(handler))
    assert poll_positive_results(adapter, since="2026-01-01") == rows


def test_poll_auto_enqueues_cases(monkeypatch, tmp_path):
    for name in ("LIS_BASE_URL", "LIS_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    rows = [{"case_ref": "CASE-POLLED-1", "specimen_no": "S1"}]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": rows})

    adapter = LisResultsAdapter(base_url="https://lis.invalid", token="t", transport=httpx.MockTransport(handler))
    conn = db.connect(tmp_path / "ledger.sqlite3")
    case_refs = poll_and_enqueue(adapter, conn, since="2026-01-01")
    assert case_refs == ["CASE-POLLED-1"]
    assert db.get_case(conn, "CASE-POLLED-1")["trigger"] == "LIS 微生物阳性轮询"
