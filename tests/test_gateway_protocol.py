"""T32 / T36：OpenAI-compatible 协议兼容性、超时语义与审计元数据。"""

import json

import httpx
import pytest

from infection_review.errors import ModelUnavailableError
from infection_review.model.gateway import ModelGateway

VALID = {
    "infection_site": "手术切口",
    "onset_date": "2026-01-04",
    "onset_evidence_ref": "EV-03",
    "tendency": "待人工判定",
    "pending_items": ["药敏结果"],
    "evidence_refs": [{"ref_id": "EV-03", "source": "EMR", "excerpt": "术后第3天切口红肿渗液"}],
}


@pytest.fixture(autouse=True)
def model_env(monkeypatch):
    monkeypatch.setenv("MODEL_BASE_URL", "https://model.invalid/v1")
    monkeypatch.setenv("MODEL_API_KEY", "sk-test")
    monkeypatch.setenv("MODEL", "hospital-model")
    monkeypatch.setenv("MODEL_TIMEOUT", "5")
    monkeypatch.setenv("MODEL_MAX_RETRIES", "2")


def test_request_body_response_parse_and_meta():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["request"] = request
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": json.dumps(VALID, ensure_ascii=False)}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8},
            },
        )

    gateway = ModelGateway(transport=httpx.MockTransport(handler))
    result = gateway.call("extract", "提示词", allowed_sites={"手术切口"})
    body = json.loads(seen["request"].content)
    assert seen["request"].url.path == "/v1/chat/completions"
    assert body["model"] == "hospital-model"
    assert body["messages"][0]["role"] == "user"
    assert body["response_format"] == {"type": "json_object"}
    assert seen["request"].headers["Authorization"] == "Bearer sk-test"
    assert result.payload == VALID | {"schema_version": "1.0"}
    assert result.meta["model"] == "hospital-model"
    assert result.meta["prompt_hash"] and result.meta["schema_version"] == "1.0"
    assert result.meta["usage"]["prompt_tokens"] == 12


def test_timeout_and_invalid_structure_raise_model_unavailable():
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("timeout", request=request)

    gateway = ModelGateway(transport=httpx.MockTransport(timeout_handler), max_retries=2, sleeper=lambda _: None)
    with pytest.raises(ModelUnavailableError):
        gateway.call("extract", "提示词")
    assert gateway.retry_delays == [0.01, 0.02]

    def bad_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"bad":1}'}}]})

    gateway2 = ModelGateway(transport=httpx.MockTransport(bad_handler), max_retries=0)
    with pytest.raises(ModelUnavailableError, match="结构校验失败"):
        gateway2.call("extract", "提示词")
