"""判定说明卡：结论、判定原则 / 依据 / 排除依据与证据引用。"""

from __future__ import annotations

from typing import Any

from infection_review.errors import SchemaError
from infection_review.evidence.citations import CitationChain


def build_judge_card(
    *,
    case_ref: str,
    draft: dict[str, Any],
    rule_results: dict[str, Any] | None = None,
    arbitration: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """每条结论必须有引用；缺引用的结论不进入判定卡。"""
    chain = CitationChain()
    for ref in draft.get("evidence_refs") or []:
        chain.normalize(ref)
    conclusions = [
        {
            "id": "C-RULE-48H",
            "text": (rule_results or {}).get("window_48h", {}).get("verdict", "待人工复核"),
            "refs": [ref["ref_id"] for ref in draft.get("evidence_refs") or [] if ref.get("source") in {"LIS", "EMR"}],
        },
        {
            "id": "C-SITE",
            "text": f"感染灶部位：{(rule_results or {}).get('site', {}).get('infection_site', '待人工确认')}",
            "refs": [ref["ref_id"] for ref in draft.get("evidence_refs") or [] if ref.get("source") in {"EMR", "OR"}],
        },
    ]
    accepted = []
    for conclusion in conclusions:
        if not conclusion["refs"]:
            continue  # 无引用不进卡
        accepted.append(conclusion)
    if not accepted:
        raise SchemaError("判定卡没有任何带引用的结论，拒绝生成")
    return {
        "case_ref": case_ref,
        "principle": "综合临床表现、流行病学、影像学、实验室检查综合判断；本卡仅为院感科复核草稿",
        "conclusions": accepted,
        "judgment_basis": (rule_results or {}).get("basis") or draft.get("conclusion_draft", {}).get("basis", []),
        "exclusion_basis": (rule_results or {}).get("exclusions") or draft.get("conclusion_draft", {}).get("exclusions", []),
        "evidence_refs": draft.get("evidence_refs") or [],
        "conflicts": (arbitration or {}).get("conflicts", []),
        "status": (arbitration or {}).get("final", draft.get("conclusion_draft", {}).get("status", "待人工复核")),
        "disclaimer": draft.get("conclusion_draft", {}).get("disclaimer", ""),
    }
