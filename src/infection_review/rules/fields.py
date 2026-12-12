"""必填字段与枚举合法性校验；失败定位到证据包具体键，不静默填空。"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from infection_review.rules.pack import DEFAULT_312, RulePack, load_pack

REQUIRED_FIELDS = (
    "manifest.case_ref",
    "lis.results[0].organism",
    "lis.results[0].specimen_date",
    "rules.infection_site",
)


def _lookup(data: dict[str, Any], dotted: str) -> Any:
    current: Any = data
    for part in dotted.replace("[0]", "").split("."):
        if not isinstance(current, dict):
            return None
        current = current.get(part)
        if isinstance(current, list):
            current = current[0] if current else None
    return current


def validate_fields(
    data: dict[str, Any],
    *,
    required: tuple[str, ...] = REQUIRED_FIELDS,
    pack: RulePack | None = None,
) -> dict[str, Any]:
    """返回合法性与逐字段问题清单（含证据包键与取数系统提示）。"""
    rule_pack = pack or load_pack(DEFAULT_312)
    issues: list[dict[str, Any]] = []
    for key in required:
        value = _lookup(data, key)
        if value in (None, "", [], {}):
            issues.append(
                {
                    "key": key,
                    "problem": "必填字段为空",
                    "source_hint": f"请从 {key.split('.')[0]} 对应系统补：{key}",
                }
            )
    enums = rule_pack.data.get("enums") or {}
    for field, allowed in enums.items():
        value = data.get(field)
        if value not in (None, "") and str(value) not in [str(item) for item in allowed]:
            issues.append(
                {"key": field, "problem": f"枚举非法，允许 {allowed}", "source_hint": f"检查规则包 {rule_pack.pack_id}"}
            )
    return {"valid": not issues, "issues": issues, "required_fields": list(required)}
