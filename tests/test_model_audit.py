"""T35 / T37：模型调用审计元数据与按病例号反查判定链。"""

import httpx
import pytest

from infection_review.ledger import db
from infection_review.ledger.queries import chain
from infection_review.model.gateway import ModelGateway
from infection_review.model.tasks import call_model_task

VALID = {
    "infection_site": "手术切口",
    "onset_date": "2026-01-04",
    "onset_evidence_ref": "EV-03",
    "tendency": "待人工判定",
    "pending_items": [],
    "evidence_refs": [{"ref_id": "EV-03", "source": "EMR", "excerpt": "切口红肿"}],
}


def test_audit_meta_and_chain(tmp_path, monkeypatch):
    monkeypatch.setenv("MODEL_BASE_URL", "https://model.invalid")
    monkeypatch.setenv("MODEL_API_KEY", "sk-test")
    monkeypatch.setenv("MODEL", "audit-model")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": __import__("json").dumps(VALID, ensure_ascii=False)}}], "usage": {"total_tokens": 20}},
        )

    gateway = ModelGateway(transport=httpx.MockTransport(handler))
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "C-AUDIT", dept="普外科")
    result = call_model_task(gateway=gateway, conn=conn, case_ref="C-AUDIT", stage="attribute", prompt="p")
    assert result["status"] == "模型草稿"
    result_chain = chain(conn, "C-AUDIT")
    audit = result_chain["timeline"][0]
    assert audit["model"] == "audit-model"
    assert audit["prompt_hash"] and audit["latency_ms"] >= 0
    assert audit["usage"] == {"total_tokens": 20}
    assert "张三" not in str(result_chain)
