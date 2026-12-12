"""T37：取数 / 模型 / 上报三处审计钩子与按病例号反查完整判定链。"""

from infection_review.ledger import db
from infection_review.ledger.audit import record_audit
from infection_review.ledger.queries import chain


def test_three_stage_audit_chain_and_no_plaintext_phi(tmp_path):
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "CASE-AUDIT", dept="普外科", trigger="检验科阳性")
    db.set_state_direct(conn, "CASE-AUDIT", "待人工复核")

    record_audit(
        conn, "CASE-AUDIT", "ingest", actor="lis",
        payload={"住院号": "12345678", "患者姓名": "张三", "specimen_no": "S-1"},
    )
    record_audit(
        conn, "CASE-AUDIT", "model", actor="gateway",
        model="test-model", prompt_hash="ph-1", schema_version="1.0",
        latency_ms=12, usage={"total_tokens": 30},
        payload={"encounter_ref": "<ENCOUNTER_REF>"},
    )
    db.insert_receipt(conn, "CASE-AUDIT", "idem-1", "hash-1", "R-AUDIT-1")
    record_audit(conn, "CASE-AUDIT", "report", actor="hais", receipt_no="R-AUDIT-1", payload_hash="hash-1")
    record_audit(conn, "CASE-AUDIT", "writeback", actor="emr", receipt_no="R-AUDIT-1", payload_hash="hash-1")

    result = chain(conn, "CASE-AUDIT")
    stages = [item.get("stage") for item in result["timeline"] if item["kind"] == "audit"]
    assert stages == ["ingest", "model", "report", "writeback"]
    assert result["receipt_count"] == 1
    model_row = next(item for item in result["timeline"] if item.get("stage") == "model")
    assert model_row["model"] == "test-model"
    assert model_row["prompt_hash"] == "ph-1"
    assert model_row["schema_version"] == "1.0"
    assert model_row["latency_ms"] == 12
    assert model_row["usage"] == {"total_tokens": 30}
    assert any(item.get("receipt_no") == "R-AUDIT-1" for item in result["timeline"])

    text = str(result)
    assert "12345678" not in text and "张三" not in text
