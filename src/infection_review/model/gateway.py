"""单一 ModelGateway（OpenAI-compatible 正式 HTTP 协议）。

业务层只调本网关，不 import 厂商 SDK。测试以 httpx.MockTransport 作协议替身，
替身只在测试数据层；产品默认路径是院内部署或云端 OpenAI-compatible 端点。
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Any

import httpx

from infection_review.config import load_settings
from infection_review.errors import AppError, ModelUnavailableError, TimeoutErrorApp
from infection_review.model.prompts import prompt_hash
from infection_review.model.schemas import SCHEMA_VERSION, validate_model_output

COMPLETIONS_PATH = "/chat/completions"


@dataclass
class GatewayResponse:
    payload: dict[str, Any]
    meta: dict[str, Any]


class ModelGateway:
    """OpenAI-compatible chat/completions + JSON response_format。"""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        transport: httpx.BaseTransport | None = None,
        sleeper: Any = None,
    ):
        conf = load_settings().require_model()
        self.base_url = (base_url or conf["base_url"]).rstrip("/")
        self.api_key = api_key or conf["api_key"]
        self.model = model or conf["model"]
        self.timeout = float(timeout or conf["timeout"] or 10)
        self.max_retries = int(max_retries if max_retries is not None else int(conf["max_retries"] or 2))
        self._sleep = sleeper or time.sleep
        self.client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            timeout=httpx.Timeout(self.timeout),
            transport=transport,
        )
        self.retry_delays: list[float] = []

    def close(self) -> None:
        self.client.close()

    def call(self, stage: str, prompt: str, *, allowed_sites: set[str] | None = None) -> GatewayResponse:
        """调用模型并做结构校验；失败语义由 ModelUnavailableError 承载。"""
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "response_format": {"type": "json_object"},
        }
        started = time.perf_counter()
        last_error: AppError | None = None
        for attempt in range(self.max_retries + 1):
            try:
                response = self.client.post(COMPLETIONS_PATH, json=body)
            except httpx.TimeoutException as exc:
                # 上层只认 MODEL_UNAVAILABLE：超时也是「模型不可达」，统一语义便于降级。
                last_error = ModelUnavailableError(
                    f"模型调用超时（第 {attempt + 1} 次）", context={"attempt": attempt, "cause": "TIMEOUT"}
                )
            except httpx.RequestError as exc:
                last_error = ModelUnavailableError(f"模型端点不可达：{exc}", context={"attempt": attempt})
            else:
                if response.status_code >= 400:
                    last_error = ModelUnavailableError(
                        f"模型端点返回 HTTP {response.status_code}", context={"attempt": attempt, "status": response.status_code}
                    )
                else:
                    try:
                        raw = response.json()["choices"][0]["message"]["content"]
                        payload = json.loads(raw) if isinstance(raw, str) else raw
                        validated = validate_model_output(payload, allowed_sites=allowed_sites)
                    except (KeyError, ValueError, TypeError, AppError) as exc:
                        last_error = ModelUnavailableError(f"模型响应解析/结构校验失败：{exc}", context={"attempt": attempt})
                    else:
                        meta = {
                            "model": self.model,
                            "prompt_hash": prompt_hash(stage),
                            "schema_version": SCHEMA_VERSION,
                            "latency_ms": int((time.perf_counter() - started) * 1000),
                            "usage": response.json().get("usage", {}) if response.content else {},
                            "attempts": attempt + 1,
                        }
                        return GatewayResponse(payload=validated, meta=meta)
            if attempt < self.max_retries:
                delay = 0.01 * (2 ** attempt)
                self.retry_delays.append(delay)
                self._sleep(delay)
                continue
            raise last_error or ModelUnavailableError("模型调用失败")
        raise last_error or ModelUnavailableError("模型调用失败")
