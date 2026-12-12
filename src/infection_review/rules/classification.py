"""附录 A 感染部位分类、危险因素勾选与相关性判定。

命中多条取最具体（描述关键词命中数最多、分类名最长），并记录次选；
所有枚举值来自规则包，映射结果附证据引用，无引用不进入报告卡。
"""

from __future__ import annotations

from typing import Any

from infection_review.rules.pack import DEFAULT_857, RulePack, load_pack

RISK_HINTS = {
    "置管": {"order_type": "置管"},
    "手术": {"operation_no": ""},
    "激素": {"order_type": "激素"},
    "免疫抑制剂": {"order_type": "免疫抑制剂"},
    "糖尿病": {"diagnosis": "糖尿病"},
}


def allowed_sites(pack: RulePack | None = None) -> set[str]:
    rule_pack = pack or load_pack(DEFAULT_857)
    return {str(item["code"]) for item in rule_pack.data.get("site_categories", []) if "code" in item}


def classify_site(text: str, *, pack: RulePack | None = None, locator: str = "") -> dict[str, Any]:
    """叙述 → 分类枚举；命中多条取最具体并记录次选。"""
    rule_pack = pack or load_pack(DEFAULT_857)
    hits: list[dict[str, Any]] = []
    for category in rule_pack.data.get("site_categories", []):
        matched = [keyword for keyword in category.get("keywords", []) if keyword in text]
        if matched:
            hits.append(
                {
                    "code": category["code"],
                    "label": category.get("label", ""),
                    "keywords": matched,
                    "specificity": len(matched) * 100 + len(str(category["code"])),
                    "evidence_ref": locator,
                }
            )
    hits.sort(key=lambda item: item["specificity"], reverse=True)
    if not hits:
        return {"infection_site": "待人工确认", "secondary": [], "evidence_ref": locator, "verdict": "需人工复核"}
    return {
        "infection_site": hits[0]["code"],
        "secondary": [item["code"] for item in hits[1:]],
        "evidence_ref": locator,
        "verdict": "判定成立" if locator else "需人工复核",
    }


def risk_factors(
    orders: list[dict[str, Any]] | None = None,
    operation: dict[str, Any] | None = None,
    diagnoses: list[str] | None = None,
    *,
    pack: RulePack | None = None,
) -> dict[str, dict[str, Any]]:
    """逐项三态：有 / 无 / 待人工确认；依据只取医嘱与手术记录，不臆断病程。"""
    rule_pack = pack or load_pack(DEFAULT_857)
    options = rule_pack.data.get("risk_factor_options") or ["有", "无", "待人工确认"]
    orders = orders or []
    diagnoses = diagnoses or []
    result: dict[str, dict[str, Any]] = {}
    for factor in RISK_HINTS:
        evidence = ""
        if factor == "手术":
            if operation:
                evidence = str(operation.get("operation_no") or "手术记录")
        elif factor == "糖尿病":
            hit = next((name for name in diagnoses if "糖尿病" in name), "")
            evidence = hit
        else:
            order = next((item for item in orders if item.get("order_type") == factor), None)
            if order:
                evidence = str(order.get("order_no") or factor)
        state = options[0] if evidence else options[1]
        result[factor] = {"state": state, "evidence": evidence, "options": list(options)}
    return result


def relation(
    *,
    complication_hint: str = "",
    pack: RulePack | None = None,
) -> dict[str, Any]:
    """感染与原发疾病关系；规则只判可判档，其余转人工。"""
    rule_pack = pack or load_pack(DEFAULT_857)
    options = rule_pack.data.get("relation_options") or ["原发疾病并发症", "独立感染", "待人工判定"]
    if complication_hint and "并发症" in complication_hint:
        value = options[0]
    else:
        value = options[-1]
    return {"relation": value, "options": list(options), "evidence_ref": complication_hint}
