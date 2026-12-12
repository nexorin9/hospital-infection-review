"""规则与模型冲突仲裁：以规则为准并标红，不丢弃模型待确认项。"""

from __future__ import annotations

from typing import Any

RULE_WINS = "规则为准"


def arbitrate(rule_result: dict[str, Any], model_result: dict[str, Any] | None) -> dict[str, Any]:
    """产出冲突条目（标红）与最终结论；模型无结果时直接取规则结论。"""
    if not model_result or model_result.get("status") != "模型草稿":
        return {
            "final": rule_result.get("verdict", "待人工复核"),
            "conflicts": [],
            "model_pending_items": [],
            "rule_priority": RULE_WINS,
        }
    model_payload = model_result.get("payload") or {}
    model_tendency = model_payload.get("tendency", "")
    rule_verdict = rule_result.get("verdict", "")
    rule_tendency = rule_result.get("tendency", "待人工复核")
    conflicts: list[dict[str, Any]] = []
    if model_tendency and model_tendency != rule_tendency and model_tendency != "待人工判定":
        conflicts.append(
            {
                "field": "判定倾向",
                "model": model_tendency,
                "rule": rule_tendency,
                "resolution": RULE_WINS,
                "severity": "red",
                "label": "标红：规则与模型冲突",
            }
        )
    return {
        "final": rule_verdict,
        "conflicts": conflicts,
        "model_pending_items": list(model_payload.get("pending_items") or []),
        "rule_priority": RULE_WINS,
    }
