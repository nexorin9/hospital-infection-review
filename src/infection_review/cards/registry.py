"""医院感染监测登记表（WS/T 312—2009 附录 B 字段集），同时作为 W1 上报报文主体。"""

from __future__ import annotations

from typing import Any

from infection_review.connectors.hais import APPENDIX_B_FIELDS


def build_registry(evidence: dict[str, Any], rules: dict[str, Any] | None = None) -> dict[str, Any]:
    """生成附录 B 字段集；缺项显式列出，不填空字符串掩盖。"""
    manifest = evidence.get("manifest") or {}
    lis = (evidence.get("lis") or {}).get("results") or []
    primary = lis[0] if lis else {}
    operation = (evidence.get("or") or {}).get("record") or {}
    rules = rules or {}
    admission = str(manifest.get("admission_at", ""))[:10]
    discharge = str(manifest.get("discharge_at", ""))[:10]
    values = {
        "监测月份": admission[:7],
        "住院号": manifest.get("encounter_ref", ""),
        "科室": manifest.get("dept", ""),
        "床号": manifest.get("bed_no", ""),
        "性别": manifest.get("sex", ""),
        "年龄": manifest.get("age", ""),
        "入院日期": admission,
        "出院日期": discharge,
        "住院天数": rules.get("length_of_stay", ""),
        "疾病诊断": manifest.get("diagnosis", ""),
        "疾病转归": manifest.get("outcome", ""),
        "切口类型": operation.get("incision_type", ""),
        "感染日期": rules.get("onset_date", ""),
        "感染诊断": rules.get("infection_diagnosis", ""),
        "感染与原发疾病关系": rules.get("relation", {}).get("relation", ""),
        "危险因素及相关性": "、".join(name for name, item in (rules.get("risk_factors") or {}).items() if item.get("state") == "有"),
        "培养标本名称": primary.get("specimen_site", ""),
        "送检日期": primary.get("specimen_date", ""),
        "病原体": primary.get("organism", ""),
        "药敏结果": primary.get("antibiotic_susceptibility", ""),
    }
    payload = {field: values.get(field, "") for field in APPENDIX_B_FIELDS}
    return {
        "fields": list(APPENDIX_B_FIELDS),
        "values": values,
        "payload": payload,  # 直接作为 W1 上报报文主体
        "missing": [field for field in APPENDIX_B_FIELDS if values.get(field) in (None, "")],
    }
