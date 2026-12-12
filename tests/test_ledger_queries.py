"""T37：台账导出与按上报时间 / 科室 / 状态过滤查询。"""

import csv

from infection_review.ledger import db
from infection_review.ledger.queries import chain


def test_filter_export_and_chain(tmp_path):
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "C-A", dept="普外科", trigger="LIS")
    db.enqueue_case(conn, "C-B", dept="呼吸内科", trigger="人工")
    db.set_state_direct(conn, "C-A", "待人工复核")
    db.write_audit(conn, "C-A", "intake", actor="lis", usage={"source": "LIS"})
    db.write_audit(conn, "C-A", "model", actor="gateway", model="m", prompt_hash="h", schema_version="1.0", latency_ms=12)

    assert [row["case_ref"] for row in db.list_cases(conn, dept="普外科")] == ["C-A"]
    assert [row["case_ref"] for row in db.list_cases(conn, state="候选")] == ["C-B"]
    target = db.export_ledger_csv(conn, tmp_path / "ledger.csv")
    with target.open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2 and rows[0]["case_ref"] in {"C-A", "C-B"}

    result = chain(conn, "C-A")
    assert result["audit_count"] == 2 and result["receipt_count"] == 0
    assert [item["stage"] for item in result["timeline"]] == ["intake", "model"]
