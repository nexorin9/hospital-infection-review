"""结构化日志：级别、脱敏病例主键、阶段、错误码、耗时。"""

from __future__ import annotations

import json
import logging
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from infection_review.evidence.phi import redact_payload

LOG_FORMAT = "json"


class PHIRedactingFilter(logging.Filter):
    """所有日志记录在落盘前过 PHI 脱敏钩子。"""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        record.msg = redact_payload(message)
        record.args = ()
        return True


def configure_logging(path: str | Path | None = "logs/infection-review.jsonl", level: int = logging.INFO) -> logging.Logger:
    """配置项目结构化日志（重复调用不会叠加 handler）。"""
    logger = logging.getLogger("infection_review")
    logger.setLevel(level)
    logger.handlers.clear()
    formatter = logging.Formatter("%(message)s")
    console = logging.StreamHandler()
    console.setFormatter(formatter)
    console.addFilter(PHIRedactingFilter())
    logger.addHandler(console)
    if path is not None:
        log_path = Path(path)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.FileHandler(log_path, encoding="utf-8")
        file_handler.setFormatter(formatter)
        file_handler.addFilter(PHIRedactingFilter())
        logger.addHandler(file_handler)
    return logger


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    case_ref: str = "",
    stage: str = "",
    error_code: str = "",
    duration_ms: int | None = None,
    **extra: Any,
) -> None:
    """写一条结构化事件；姓名与住院号由 filter 再兜底脱敏。"""
    payload = {
        "at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "level": "INFO",
        "event": event,
        "case_ref": case_ref,
        "stage": stage,
        "error_code": error_code,
        "duration_ms": duration_ms,
        **extra,
    }
    logger.info(json.dumps(payload, ensure_ascii=False, sort_keys=True))


@contextmanager
def timed(logger: logging.Logger, event: str, *, case_ref: str = "", stage: str = "") -> Iterator[None]:
    """记录阶段耗时；异常时写错误码后原样抛出。"""
    from infection_review.errors import AppError

    started = time.perf_counter()
    try:
        yield
    except AppError as exc:
        log_event(
            logger,
            event,
            case_ref=case_ref,
            stage=stage,
            error_code=exc.code,
            duration_ms=int((time.perf_counter() - started) * 1000),
            message=str(exc),
        )
        raise
    else:
        log_event(
            logger,
            event,
            case_ref=case_ref,
            stage=stage,
            duration_ms=int((time.perf_counter() - started) * 1000),
        )
