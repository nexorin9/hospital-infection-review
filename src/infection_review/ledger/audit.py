"""取数 / 模型 / 上报三处钩子的审计写入（写入前过 PHI 脱敏钩子）。"""

from __future__ import annotations

from typing import Any

from infection_review.evidence.phi import redact_payload
from infection_review.ledger import db


def record_audit(
    conn,
    case_ref: str,
    stage: str,
    *,
    actor: str = "",
    payload: dict[str, Any] | None = None,
    receipt_no: str | None = None,
    **meta: Any,
) -> int:
    """只留哈希与脱敏主键；usage / context 先脱敏再落库。"""
    safe = redact_payload(payload or {})
    extra = dict(meta)
    explicit_usage = extra.pop("usage", None)
    explicit_hash = extra.pop("payload_hash", None)
    usage = explicit_usage if explicit_usage is not None else safe
    safe_usage = redact_payload(usage, field="usage")
    if not isinstance(safe_usage, dict):
        safe_usage = {"value": safe_usage}
    digest = explicit_hash or (safe.get("payload_hash") if isinstance(safe, dict) else None)
    return db.write_audit(
        conn,
        case_ref,
        stage,
        actor=actor,
        receipt_no=receipt_no,
        payload_hash=str(digest) if digest else None,
        usage=safe_usage,
        **extra,
    )
