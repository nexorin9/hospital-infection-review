"""配置面：凭据只从环境变量读，缺失即报错，绝不降级到本地替身。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from infection_review.errors import UpstreamMissingError

SYSTEMS = ("lis", "emr", "his", "or", "hais")


def load_dotenv(path: str | Path = ".env") -> dict[str, str]:
    """读取 .env 到进程环境（已存在的环境变量优先，不覆盖）。"""
    config_path = Path(path)
    if not config_path.is_file():
        return {}
    loaded: dict[str, str] = {}
    for raw in config_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        loaded[key] = value
        os.environ.setdefault(key, value)
    return loaded


@dataclass(frozen=True)
class Settings:
    base_urls: dict[str, str] = field(default_factory=dict)
    api_tokens: dict[str, str] = field(default_factory=dict)
    model: dict[str, str] = field(default_factory=dict)

    def require(self, system: str) -> tuple[str, str]:
        """返回 (base_url, token)；缺变量时错误里逐字点名。"""
        name = system.lower()
        if name not in SYSTEMS:
            raise UpstreamMissingError(f"未知系统：{system}")
        missing = [
            variable
            for variable in (f"{name.upper()}_BASE_URL", f"{name.upper()}_API_TOKEN")
            if not os.environ.get(variable)
        ]
        if missing:
            raise UpstreamMissingError(
                f"{name.upper()} 凭据缺失：{', '.join(missing)}；请在 .env 填入并导出为环境变量",
                context={"missing_vars": missing},
            )
        return os.environ[f"{name.upper()}_BASE_URL"], os.environ[f"{name.upper()}_API_TOKEN"]

    def require_model(self) -> dict[str, str]:
        missing = [
            name for name in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL") if not os.environ.get(name)
        ]
        if missing:
            raise UpstreamMissingError(
                f"模型端点配置缺失：{', '.join(missing)}；不会静默降级到本地替身",
                context={"missing_vars": missing},
            )
        return {
            "base_url": os.environ["MODEL_BASE_URL"],
            "api_key": os.environ["MODEL_API_KEY"],
            "model": os.environ["MODEL"],
            "timeout": os.environ.get("MODEL_TIMEOUT", "10"),
            "max_retries": os.environ.get("MODEL_MAX_RETRIES", "2"),
        }


def load_settings(*, dotenv: str | Path = ".env", autoload: bool = True) -> Settings:
    """从环境变量构建配置快照（不打印任何取值）。"""
    if autoload:
        load_dotenv(dotenv)
    return Settings(
        base_urls={name: os.environ.get(f"{name.upper()}_BASE_URL", "") for name in SYSTEMS},
        api_tokens={name: os.environ.get(f"{name.upper()}_API_TOKEN", "") for name in SYSTEMS},
        model={
            key: os.environ.get(variable, "")
            for key, variable in (
                ("base_url", "MODEL_BASE_URL"),
                ("api_key", "MODEL_API_KEY"),
                ("model", "MODEL"),
                ("timeout", "MODEL_TIMEOUT"),
                ("max_retries", "MODEL_MAX_RETRIES"),
            )
        },
    )
