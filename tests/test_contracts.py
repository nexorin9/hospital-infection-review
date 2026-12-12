"""T14：六个端点请求 URL / 头 / 体字段与 spec.md §3 逐字一致。

协议替身只在测试文件里（httpx.MockTransport），不是产品默认路径。
"""

import httpx
import pytest

from infection_review.connectors.emr import EmrDocumentsAdapter
from infection_review.connectors.hais import APPENDIX_B_FIELDS, HaisReportWriter, idempotency_key
from infection_review.connectors.his import HisOrdersAdapter
from infection_review.connectors.lis import LisResultsAdapter
from infection_review.connectors.or_client import OrRecordAdapter

pytestmark = pytest.mark.usefixtures("clear_upstream_env")


@pytest.fixture
def clear_upstream_env(monkeypatch):
    for name in ("LIS", "EMR", "HIS", "OR", "HAIS"):
        monkeypatch.delenv(f"{name}_BASE_URL", raising=False)
        monkeypatch.delenv(f"{name}_API_TOKEN", raising=False)


def _capture(handler):
    seen = {}

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen["request"] = request
        return handler(request)

    return httpx.MockTransport(wrapped), seen


def test_r1_lis_contract():
    transport, seen = _capture(lambda request: httpx.Response(200, json={"results": []}))
    adapter = LisResultsAdapter(base_url="https://lis.invalid", token="TOKEN-LIS", transport=transport)
    adapter.fetch_positive("2026-01-01")
    request = seen["request"]
    assert request.method == "GET"
    assert request.url.path == "/api/v1/clinical-results"
    assert dict(request.url.params) == {"category": "MICRO", "organism_positive": "true", "from": "2026-01-01"}
    assert request.headers["Authorization"] == "Bearer TOKEN-LIS"


def test_r2_emr_contract():
    transport, seen = _capture(lambda request: httpx.Response(200, json={"documents": []}))
    EmrDocumentsAdapter(base_url="https://emr.invalid", token="TOKEN-EMR", transport=transport).fetch_documents("ENC-1")
    request = seen["request"]
    assert request.url.path == "/api/v1/encounters/ENC-1/documents"
    assert request.headers["Authorization"] == "Bearer TOKEN-EMR"


def test_r3_his_contract():
    transport, seen = _capture(lambda request: httpx.Response(200, json={"orders": []}))
    HisOrdersAdapter(base_url="https://his.invalid", token="TOKEN-HIS", transport=transport).fetch_orders("ENC-1")
    assert seen["request"].url.path == "/api/v1/encounters/ENC-1/orders"


def test_r4_or_contract():
    transport, seen = _capture(lambda request: httpx.Response(200, json={"record": {"operation_no": "OP-1"}}))
    OrRecordAdapter(base_url="https://or.invalid", token="TOKEN-OR", transport=transport).fetch_record("OP-1")
    assert seen["request"].url.path == "/api/v1/operations/OP-1/record"


def test_w1_hais_contract():
    transport, seen = _capture(lambda request: httpx.Response(200, json={"receipt_no": "R-1"}))
    writer = HaisReportWriter(base_url="https://hais.invalid", token="TOKEN-HAIS", transport=transport)
    key = idempotency_key("ENC-1", "手术切口感染", "2026-01-01")
    body = {field: "" for field in APPENDIX_B_FIELDS}
    writer.submit(body, key=key)
    request = seen["request"]
    assert request.method == "POST"
    assert request.url.path == "/api/v1/infection-case-reports"
    assert request.headers["Idempotency-Key"] == key
    assert request.headers["Authorization"] == "Bearer TOKEN-HAIS"
    assert list(__import__("json").loads(request.content).keys()) == list(APPENDIX_B_FIELDS)


def test_w2_emr_receipt_contract():
    from infection_review.connectors.hais import EmrReceiptWriter

    transport, seen = _capture(lambda request: httpx.Response(200, json={"ok": True}))
    writer = EmrReceiptWriter(base_url="https://emr.invalid", token="TOKEN-EMR", transport=transport)
    writer.write_receipt({"encounter_id": "ENC-1", "receipt_no": "R-1", "reported_at": "2026-01-02", "report_ref": "K"})
    request = seen["request"]
    import json

    assert request.url.path == "/api/v1/infection-case-reports"
    assert set(json.loads(request.content)) == {"encounter_id", "receipt_no", "reported_at", "report_ref"}
