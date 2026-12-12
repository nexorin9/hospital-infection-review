"""模型结构化输出 schema 与校验；每条结论必须有引用。"""

from __future__ import annotations

from datetime import date
from typing import Any

from infection_review.errors import SchemaError

SCHEMA_VERSION = "1.0"
TENDENCIES = ("医院感染", "非医院感染", "待人工判定")

REQUIRED_FIELDS = ("infection_site", "onset_date", "onset_evidence_ref", "tendency", "pending_items", "evidence_refs")


def _valid_date(value: Any) -> bool:
    try:
        date.fromisoformat(str(value)[:10])
        return True
    except (ValueError, TypeError):
        return False


def validate_model_output(payload: Any, *, allowed_sites: set[str] | None = None) -> dict[str, Any]:
    """枚举合法、日期可解析、每条结论都有引用；失败抛 SchemaError。"""
    if not isinstance(payload, dict):
        raise SchemaError("模型输出必须是 JSON 对象")
    missing = [key for key in REQUIRED_FIELDS if key not in payload]
    if missing:
        raise SchemaError(f"模型输出缺字段：{', '.join(missing)}")
    if allowed_sites is not None and payload["infection_site"] not in allowed_sites:
        raise SchemaError(f"模型感染部位不在规则包枚举内：{payload['infection_site']}")
    if not _valid_date(payload["onset_date"]):
        raise SchemaError(f"模型发病日期不可解析：{payload['onset_date']}")
    if not str(payload.get("onset_evidence_ref") or "").strip():
        raise SchemaError("模型发病日期缺原文段落引用，拒绝进入判定卡")
    refs = payload.get("evidence_refs")
    if not isinstance(refs, list) or not refs:
        raise SchemaError("模型输出没有证据引用列表")
    for ref in refs:
        if not isinstance(ref, dict) or not all(str(ref.get(key) or "").strip() for key in ("ref_id", "source", "excerpt")):
            raise SchemaError(f"模型证据引用不完整：{ref}")
    if payload["tendency"] not in TENDENCIES:
        raise SchemaError(f"模型判定倾向非法：{payload['tendency']}")
    if not isinstance(payload.get("pending_items"), list):
        raise SchemaError("模型待确认项必须是数组")
    return {
        "schema_version": SCHEMA_VERSION,
        "infection_site": str(payload["infection_site"]),
        "onset_date": str(payload["onset_date"])[:10],
        "onset_evidence_ref": str(payload["onset_evidence_ref"]),
        "tendency": str(payload["tendency"]),
        "pending_items": list(payload["pending_items"]),
        "evidence_refs": list(refs),
    }
