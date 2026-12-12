"""T11：HIS 医嘱读客户端。"""

import httpx

from infection_review.connectors.his import ORDER_FIELDS, HisOrdersAdapter


def test_fetch_orders(monkeypatch):
    monkeypatch.delenv("HIS_BASE_URL", raising=False)
    monkeypatch.delenv("HIS_API_TOKEN", raising=False)
    order = {key: f"value-{key}" for key in ORDER_FIELDS}

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v1/encounters/ENC-9/orders"
        return httpx.Response(200, json={"orders": [order]})

    adapter = HisOrdersAdapter(base_url="https://his.invalid", token="t", transport=httpx.MockTransport(handler))
    assert adapter.fetch_orders("ENC-9")["orders"] == [order]
