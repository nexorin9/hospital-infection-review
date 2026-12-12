"""T12：手麻手术记录读客户端。"""

import httpx

from infection_review.connectors.or_client import RECORD_FIELDS, OrRecordAdapter


def test_fetch_or_record_fields(monkeypatch):
    monkeypatch.delenv("OR_BASE_URL", raising=False)
    monkeypatch.delenv("OR_API_TOKEN", raising=False)
    record = {key: f"value-{key}" for key in RECORD_FIELDS}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/operations/OP-9/record"
        return httpx.Response(200, json={"record": record})

    adapter = OrRecordAdapter(base_url="https://or.invalid", token="t", transport=httpx.MockTransport(handler))
    fetched = adapter.fetch_record("OP-9")["record"]
    assert all(key in fetched for key in RECORD_FIELDS)
