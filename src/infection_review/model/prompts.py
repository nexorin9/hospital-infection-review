"""抽取 / 归因 / 成卡三段提示与 prompt_hash。

硬约束：感染灶首现日期必须回指原文段落位置；模型只出草稿，不推进状态。
"""

from __future__ import annotations

import hashlib

from infection_review.model.schemas import SCHEMA_VERSION

EXTRACT_TEMPLATE = """你是医院感染病例证据抽取助手。仅从给定原文摘取事实，不推断、不诊断。
输出 JSON：{"paragraph_locator": "文档号+段落号", "excerpt": "逐字原文", "onset_date": "YYYY-MM-DD"}
硬规则：onset_date 必须能在 excerpt 中找到依据；没有明确日期时输出 null 并列入待确认项。
原文：{evidence_text}
"""

ATTRIBUTE_TEMPLATE = """你是医院感染判定归因助手。基于已抽取事实给出结构化草稿，不输出诊断或治疗建议。
感染灶首现日期必须带 paragraph_locator；证据之间矛盾时列为待确认项，不自行纠正。
输出字段：infection_site / onset_date / onset_evidence_ref / tendency / pending_items / evidence_refs。
schemas_version={schema_version}
抽取结果：{extracted}
"""

CARD_TEMPLATE = """你是医院感染判定成卡助手。把归因草稿整理为院感科复核用判定说明卡草稿。
每条结论必须带 evidence_refs 中的引用号；无引用结论直接丢弃。
不得自动签名、不得上报、不得写回。
schema_version={schema_version}
归因结果：{attributed}
"""

TEMPLATES = {
    "extract": EXTRACT_TEMPLATE,
    "attribute": ATTRIBUTE_TEMPLATE,
    "card": CARD_TEMPLATE,
}


def prompt_hash(stage: str) -> str:
    """提示模板 + schema 版本共同参与哈希，供审计表留痕。"""
    if stage not in TEMPLATES:
        raise KeyError(f"未知提示阶段：{stage}")
    raw = f"{stage}|{SCHEMA_VERSION}|{TEMPLATES[stage]}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def render(stage: str, **values: str) -> str:
    template = TEMPLATES[stage]
    values.setdefault("schema_version", SCHEMA_VERSION)
    # 模板里含 JSON 示例的大括号，不能用 str.format；只替换已知占位符。
    for key, value in values.items():
        template = template.replace("{" + key + "}", str(value))
    return template
