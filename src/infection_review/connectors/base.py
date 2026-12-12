"""六个读/写端点共用的 httpx 连接器基类。

正式路径是真实 HTTP/JSON：base_url 与 Bearer token 只从环境变量读，
缺失时启动即报错并点名变量；测试用 httpx.MockTransport 注入协议替身，
替身只在测试数据层，产品默认路径绝不指向本地替身。
"""

from __future__ import annotations

import time
from typing import Any, Callable

import httpx

from infection_review.config import load_settings
from infection_review.errors import (
    NOT_FOUND,
    SERVER_ERROR,
    TIMEOUT,
    UNAUTHORIZED,
    AppError,
    NotFoundError,
    ServerError,
    TimeoutErrorApp,
    UnauthorizedError,
    UpstreamMissingError,
)

ERROR_BY_STATUS = {
    401: UNAUTHORIZED,
    403: UNAUTHORIZED,
    404: NOT_FOUND,
}


class BaseConnector:
    """错误码、超时、指数退避、凭据位在此收敛。"""

    system = "base"

    def __init__(
        self,
        *,
        base_url: str | None = None,
        token: str | None = None,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 5.0,
        max_retries: int = 2,
        backoff_base: float = 0.05,
        sleeper: Callable[[float], None] | None = None,
    ):
        if base_url is None or token is None:
            settings = load_settings()
            if not base_url:
                base_url = settings.base_urls.get(self.system, "")
            if not token:
                token = settings.api_tokens.get(self.system, "")
        missing = [
            f"{self.system.upper()}_BASE_URL" if not base_url else "",
            f"{self.system.upper()}_API_TOKEN" if not token else "",
        ]
        missing = [item for item in missing if item]
        if missing:
            raise UpstreamMissingError(
                f"{self.system.upper()} 凭据缺失：{', '.join(missing)}，不会降级到本地替身",
                context={"missing_vars": missing},
            )
        self.base_url = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._sleep = sleeper or time.sleep
        self.client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
            timeout=httpx.Timeout(timeout),
            transport=transport,
        )
        self.call_log: list[dict[str, Any]] = []
        self.retry_delays: list[float] = []

    def close(self) -> None:
        self.client.close()

    def __enter__(self) -> "BaseConnector":
        return self

    def __exit__(self, *_: Any) -> None:
        self.close()

    def _record(self, method: str, path: str, kwargs: dict[str, Any], response: httpx.Response | None, error: str = "") -> None:
        self.call_log.append(
            {
                "method": method,
                "url": str(self.client.build_request(method, path, **{k: v for k, v in kwargs.items() if k in ("params", "json", "headers", "content")}).url),
                "headers": dict(kwargs.get("headers") or {}),
                "body": kwargs.get("json"),
                "status": response.status_code if response is not None else None,
                "error_code": error,
            }
        )

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        expect_json: bool = True,
    ) -> Any:
        """发一次真实 HTTP 请求；超时/5xx 指数退避，其他错误立刻映射固定错误码。"""
        kwargs: dict[str, Any] = {"params": params, "headers": headers or {}}
        if json_body is not None:
            kwargs["json"] = json_body
        last_error: AppError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.request(method, path, **kwargs)
            except httpx.TimeoutException as exc:
                last_error = TimeoutErrorApp(f"{self.system.upper()} 请求超时：{method} {path}", context={"attempt": attempt})
            except httpx.RequestError as exc:
                last_error = ServerError(f"{self.system.upper()} 请求失败：{exc}", context={"attempt": attempt})
            else:
                if response.status_code < 400:
                    self._record(method, path, kwargs, response)
                    return response.json() if expect_json and response.content else response
                code = ERROR_BY_STATUS.get(response.status_code, SERVER_ERROR if response.status_code >= 500 else "SCHEMA_INVALID")
                last_error = AppError(
                    f"{self.system.upper()} 返回 HTTP {response.status_code}：{method} {path}",
                    code=code,
                    context={"status": response.status_code, "attempt": attempt},
                )
                self._record(method, path, kwargs, response, error=code)
                if response.status_code < 500:
                    raise last_error
            if last_error is None:
                raise ServerError("未预期的连接器状态")
            if attempt < self.max_retries and last_error.code in {TIMEOUT, SERVER_ERROR}:
                delay = self.backoff_base * (2 ** attempt)
                self.retry_delays.append(delay)
                self._sleep(delay)
                continue
            raise last_error
        assert last_error is not None
        raise last_error


def error_code_of(exc: BaseException) -> str:
    """把异常映射为固定错误码（未识别按 SCHEMA_INVALID）。"""
    if isinstance(exc, AppError):
        return exc.code
    if isinstance(exc, httpx.TimeoutException):
        return TIMEOUT
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        return ERROR_BY_STATUS.get(status, SERVER_ERROR if status >= 500 else "SCHEMA_INVALID")
    return "SCHEMA_INVALID"
