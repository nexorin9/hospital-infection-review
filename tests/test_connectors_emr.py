"""T11：EMR 文档读客户端。"""

import httpx
import pytest

from infection_review.connectors.emr import DOCUMENT_FIELDS, EmrDocumentsAdapter


def test_fetch_documents(monkeypatch):
    monkeypatch.delenv("EMR_BASE_URL", raising=False)
    monkeypatch.delenv("EMR_API_TOKEN", raising=False)
    doc = {key: f"value-{key}" for key in DOCUMENT_FIELDS}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/encounters/ENC-9/documents"
        return httpx.Response(200, json={"documents": [doc]})

    adapter = EmrDocumentsAdapter(base_url="https://emr.invalid", token="t", transport=httpx.MockTransport(handler))
    assert adapter.fetch_documents("ENC-9")["documents"] == [doc]


def test_missing_token_raises(monkeypatch):
    monkeypatch.delenv("EMR_BASE_URL", raising=False)
    monkeypatch.delenv("EMR_API_TOKEN", raising=False)
    with pytest.raises(Exception, match="EMR_API_TOKEN"):
        EmrDocumentsAdapter()
