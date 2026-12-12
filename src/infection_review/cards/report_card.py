"""医院感染病例报告卡（附录二口径字段集）。"""

from __future__ import annotations

from typing import Any

REPORT_CARD_FIELDS = (
    "病例号",
    "住院号",
    "科室",
    "床号",
    "性别",
    "年龄",
    "入院日期",
    "出院日期",
    "感染日期",
    "感染部位",
    "感染诊断",
    "病原体",
    "药敏结果",
    "切口类型",
    "感染与原发疾病关系",
    "危险因素",
    "填报人",
    "填报日期",
)


def build_report_card(evidence: dict[str, Any], rules: dict[str, Any] | None = None) -> dict[str, Any]:
    """按字段名与官方表一致的口径生成报告卡（未取到的字段留空并列缺项）。"""
    manifest = evidence.get("manifest") or {}
    lis = (evidence.get("lis") or {}).get("results") or []
    primary = lis[0] if lis else {}
    operation = (evidence.get("or") or {}).get("record") or {}
    rules = rules or {}
    values = {
        "病例号": manifest.get("case_ref", ""),
        "住院号": manifest.get("encounter_ref", ""),
        "科室": manifest.get("dept", ""),
        "床号": manifest.get("bed_no", ""),
        "性别": manifest.get("sex", ""),
        "年龄": manifest.get("age", ""),
        "入院日期": str(manifest.get("admission_at", ""))[:10],
        "出院日期": str(manifest.get("discharge_at", ""))[:10],
        "感染日期": rules.get("onset_date", ""),
        "感染部位": rules.get("site", {}).get("infection_site", ""),
        "感染诊断": rules.get("infection_diagnosis", ""),
        "病原体": primary.get("organism", ""),
        "药敏结果": primary.get("antibiotic_susceptibility", ""),
        "切口类型": operation.get("incision_type", ""),
        "感染与原发疾病关系": rules.get("relation", {}).get("relation", ""),
        "危险因素": "、".join(name for name, item in (rules.get("risk_factors") or {}).items() if item.get("state") == "有"),
        "填报人": "",
        "填报日期": "",
    }
    missing = [field for field in REPORT_CARD_FIELDS if values.get(field) in (None, "")]
    return {"fields": REPORT_CARD_FIELDS, "values": values, "missing": missing}
