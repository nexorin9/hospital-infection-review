"""WS/T 312—2009 式 B.1 / B.2 发病率复算。

分母缺失返回「不可计算」而不是 0；分子分母口径由规则包参数切换。
"""

from __future__ import annotations

from typing import Any

from infection_review.rules.pack import DEFAULT_312, RulePack, load_pack


def compute_rate(
    *,
    numerator: Any,
    denominator: Any,
    formula: str = "R-FORMULA-B1",
    pack: RulePack | None = None,
) -> dict[str, Any]:
    """按规则包参数复算；分母缺失/为 0 时明确不可计算。"""
    rule_pack = pack or load_pack(DEFAULT_312)
    params = rule_pack.params(formula)
    multiplier = float(params.get("multiplier", 100))
    if denominator in (None, ""):
        return {
            "computable": False,
            "rate": None,
            "reason": "分母缺失（同期住院患者数），不可计算；不得按 0 处理",
            "formula": formula,
        }
    try:
        denominator_value = float(denominator)
        numerator_value = float(numerator)
    except (TypeError, ValueError):
        return {"computable": False, "rate": None, "reason": "分子或分母不可解析", "formula": formula}
    if denominator_value <= 0:
        return {"computable": False, "rate": None, "reason": "分母为 0，不可计算", "formula": formula}
    rate = numerator_value / denominator_value * multiplier
    return {
        "computable": True,
        "rate": round(rate, 4),
        "unit": "%",
        "formula": formula,
        "numerator_key": params.get("numerator_key"),
        "denominator_key": params.get("denominator_key"),
        "basis": rule_pack.entry(formula).get("statement"),
    }
