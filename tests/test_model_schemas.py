"""T33 / T36：结构化输出校验失败 → 待人工判定且业务状态不推进。"""

import json

import httpx
import pytest

from infection_review.errors import SchemaError
from infection_review.ledger import db
from infection_review.model.gateway import ModelGateway
from infection_review.model.schemas import validate_model_output
from infection_review.model.tasks import call_model_task

BASE = {
    "infection_site": "手术切口",
    "onset_date": "2026-01-04",
    "onset_evidence_ref": "EV-03",
    "tendency": "待人工判定",
    "pending_items": [],
    "evidence_refs": [{"ref_id": "EV-03", "source": "EMR", "excerpt": "切口红肿"}],
}


def test_valid_output():
    result = validate_model_output(BASE, allowed_sites={"手术切口"})
    assert result["schema_version"] == "1.0"


@pytest.mark.parametrize(
    "mutation",
    [
        {"infection_site": "未知部位"},
        {"onset_date": "不是日期"},
        {"onset_evidence_ref": ""},
        {"tendency": "确诊"},
        {"evidence_refs": []},
    ],
)
def test_invalid_output_rejected(mutation):
    with pytest.raises(SchemaError):
        validate_model_output(BASE | mutation, allowed_sites={"手术切口"})


def test_invalid_structure_degrades_without_state_change(tmp_path, monkeypatch):
    for name in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL", "MODEL_TIMEOUT", "MODEL_MAX_RETRIES"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MODEL_BASE_URL", "https://model.invalid")
    monkeypatch.setenv("MODEL_API_KEY", "sk-test")
    monkeypatch.setenv("MODEL", "m")
    monkeypatch.setenv("MODEL_MAX_RETRIES", "0")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps({"bad": 1})}}]})

    gateway = ModelGateway(transport=httpx.MockTransport(handler))
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "C-MODEL")
    db.set_state_direct(conn, "C-MODEL", "待人工复核")
    before = db.get_case(conn, "C-MODEL")["state"]
    result = call_model_task(gateway=gateway, conn=conn, case_ref="C-MODEL", stage="extract", prompt="p")
    assert result["status"] == "待人工判定"
    assert result["conclusion"] is None
    assert result["side_effects"] == {"state_advanced": False, "written_back": False, "reported": False}
    assert db.get_case(conn, "C-MODEL")["state"] == before
