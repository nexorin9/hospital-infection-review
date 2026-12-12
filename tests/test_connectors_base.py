"""T8：连接器基类错误码、凭据位与指数退避。"""

import httpx
import pytest

from infection_review.connectors.base import BaseConnector
from infection_review.errors import (
    NOT_FOUND,
    SERVER_ERROR,
    TIMEOUT,
    UNAUTHORIZED,
    UPSTREAM_MISSING,
    AppError,
    UpstreamMissingError,
)


class DemoConnector(BaseConnector):
    system = "lis"


def test_credentials_missing_names_variable(monkeypatch):
    for name in ("LIS_BASE_URL", "LIS_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(UpstreamMissingError) as exc:
        DemoConnector()
    assert "LIS_BASE_URL" in str(exc.value) and "LIS_API_TOKEN" in str(exc.value)


def test_status_codes_map_to_fixed_error_codes(monkeypatch):
    monkeypatch.delenv("LIS_BASE_URL", raising=False)
    monkeypatch.delenv("LIS_API_TOKEN", raising=False)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(404, json={"error": "missing"})

    connector = DemoConnector(base_url="https://lis.invalid", token="t", transport=httpx.MockTransport(handler))
    with pytest.raises(AppError) as exc:
        connector.request("GET", "/x")
    assert exc.value.code == NOT_FOUND
    assert len(calls) == 1


def test_timeout_and_5xx_retry_with_exponential_backoff(monkeypatch):
    monkeypatch.delenv("LIS_BASE_URL", raising=False)
    monkeypatch.delenv("LIS_API_TOKEN", raising=False)
    attempts = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["n"] += 1
        return httpx.Response(503, json={"error": "busy"})

    connector = DemoConnector(
        base_url="https://lis.invalid",
        token="t",
        transport=httpx.MockTransport(handler),
        max_retries=2,
        backoff_base=0.01,
        sleeper=lambda _: None,
    )
    with pytest.raises(AppError) as exc:
        connector.request("GET", "/x")
    assert exc.value.code == SERVER_ERROR
    assert attempts["n"] == 3
    assert connector.retry_delays == [0.01, 0.02]


def test_unauthorized_does_not_retry(monkeypatch):
    monkeypatch.delenv("LIS_BASE_URL", raising=False)
    monkeypatch.delenv("LIS_API_TOKEN", raising=False)
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(401, json={})

    connector = DemoConnector(base_url="https://lis.invalid", token="t", transport=httpx.MockTransport(handler))
    with pytest.raises(AppError) as exc:
        connector.request("GET", "/x")
    assert exc.value.code == UNAUTHORIZED
    assert len(calls) == 1
