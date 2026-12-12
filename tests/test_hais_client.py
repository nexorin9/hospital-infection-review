"""T13：W1 幂等键、头、退避重试与同键只落一条回执。"""

import httpx
import pytest

from infection_review.connectors.hais import HaisReportWriter, idempotency_key, payload_hash


def test_idempotency_key_is_stable_and_ordered():
    key = idempotency_key("ENC-1", "手术切口感染", "2026-01-01")
    assert key == idempotency_key("ENC-1", "手术切口感染", "2026-01-01")
    assert key != idempotency_key("ENC-1", "手术切口感染", "2026-01-02")
    assert len(payload_hash({"a": 1})) == 64


def test_retry_reuses_same_idempotency_key(monkeypatch):
    for name in ("HAIS_BASE_URL", "HAIS_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers["Idempotency-Key"])
        return httpx.Response(500 if len(seen) == 1 else 200, json={"receipt_no": "R-1"})

    writer = HaisReportWriter(
        base_url="https://hais.invalid",
        token="t",
        transport=httpx.MockTransport(handler),
        max_retries=1,
        backoff_base=0.01,
        sleeper=lambda _: None,
    )
    result = writer.submit({"监测月份": "2026-01"}, key="KEY-1")
    assert result["receipt_no"] == "R-1"
    assert seen == ["KEY-1", "KEY-1"]
