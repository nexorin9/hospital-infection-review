"""最窄判定主干：原始证据 → 判定说明草稿。

设计约束（与产品主线一致，不是 demo 妥协）：

1. **两道闸门的第一道：必填输入齐备**。证据不齐时该步不产出结论，
   而是把缺项写成**显式待补项**（缺哪项 / 来自哪个系统 / 找谁补），
   不用 ``None`` 或默认值把缺口掩盖过去。
2. **结论永远是草稿**。本步只做「证据齐备性检查 + 事实性依据摘录」，
   判定倾向、48 h / 14 d 时间窗与排除依据由规则层与模型层在后续步骤给出；
   本步不推进业务状态、不上报、不回写。
3. **每条依据都要能回指原文**。依据以证据引用（记录号 + 字段 + 原文片段）落库，
   便于院感科逐条核对。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

#: 标本部位 → 感染灶部位的粗粒度对照。
#: 正式口径（WS/T 857—2025 附录 A 分类表）由版本化规则包给出，此处只做占位对照，
#: 用于发现「标本部位与叙述部位不一致」这类需要人工确认的情形。
SPECIMEN_SITE_TO_INFECTION_SITE: dict[str, str] = {
    "尿液": "泌尿道",
    "痰液": "呼吸道",
    "血液": "血流",
    "切口分泌物": "手术切口",
    "伤口分泌物": "手术切口",
    "脑脊液": "中枢神经系统",
}

#: 叙述型病程中可能出现的感染灶部位关键词（粗粒度，占位）
NARRATIVE_SITE_KEYWORDS: dict[str, str] = {
    "切口": "手术切口",
    "泌尿道刺激征": "泌尿道",
    "尿路刺激征": "泌尿道",
    "呼吸道症状": "呼吸道",
    "咳嗽咳痰": "呼吸道",
    "菌血症": "血流",
    "寒战高热": "血流",
}

#: 病程类文档类型（用于判断「是否有叙述型证据」）
PROGRESS_NOTE_TYPES = ("日常病程记录", "首次病程记录", "病程记录", "疑难病例讨论")

_EXCERPT_LIMIT = 60


def _excerpt(text: str) -> str:
    text = (text or "").strip().replace("\n", " ")
    return text if len(text) <= _EXCERPT_LIMIT else text[:_EXCERPT_LIMIT] + "…"


def _ref(ref_id: str, source: str, record_id: str, field: str, excerpt: str) -> dict[str, Any]:
    """构造一条证据引用（可回指到具体记录的字段与原文片段）。"""
    return {
        "ref_id": ref_id,
        "source": source,
        "record_id": record_id,
        "field": field,
        "excerpt": _excerpt(excerpt),
    }


def _pending(
    item: str,
    source_system: str,
    owner: str,
    reason: str,
    blocking: bool = True,
) -> dict[str, Any]:
    """构造一条待补项：缺哪项、来自哪个系统、找谁补。"""
    return {
        "item": item,
        "source_system": source_system,
        "owner": owner,
        "reason": reason,
        "blocking": blocking,
    }


def _narrative_sites(documents: list[dict[str, Any]]) -> list[tuple[dict[str, Any], str]]:
    """扫描叙述型文档，命中的感染灶部位关键词 → (文档, 部位)。"""
    hits: list[tuple[dict[str, Any], str]] = []
    for doc in documents:
        body = doc.get("body_text") or ""
        for keyword, site in NARRATIVE_SITE_KEYWORDS.items():
            if keyword in body:
                hits.append((doc, site))
    return hits


def build_draft(bundle: dict[str, Any]) -> dict[str, Any]:
    """由原始证据生成一份判定说明草稿。

    返回结构（顶层四个必备字段）::

        {
            "case_ref": str,
            "conclusion_draft": {...},   # 结论草稿（状态、倾向、依据、排除依据、责任声明）
            "evidence_refs": [...],      # 证据引用，逐条可回指原文
            "pending_items": [...],      # 待补项：缺哪项 / 来自哪个系统 / 找谁补
            ...
        }
    """
    manifest = bundle.get("manifest") or {}
    lis_results = (bundle.get("lis") or {}).get("results") or []
    documents = (bundle.get("emr") or {}).get("documents") or []
    orders = (bundle.get("his") or {}).get("orders") or []
    operation = (bundle.get("or") or {}).get("record") or {}

    case_ref = manifest.get("case_ref") or "<CASE_REF>"
    evidence_refs: list[dict[str, Any]] = []
    pending_items: list[dict[str, Any]] = []
    basis: list[str] = []

    # ---------- 必填输入齐备性检查 ----------
    primary = lis_results[0] if lis_results else None
    if primary is None:
        pending_items.append(
            _pending(
                "微生物阳性结果",
                "检验系统 LIS",
                "检验科微生物室",
                "未取到 category=MICRO 且 organism_positive=true 的培养结果",
            )
        )
    else:
        evidence_refs.append(
            _ref(
                "EV-01",
                "LIS",
                primary.get("specimen_no") or "<SPECIMEN_REF>",
                "organism / specimen_site / specimen_date",
                f"{primary.get('organism')}；标本部位 {primary.get('specimen_site')}；"
                f"送检 {primary.get('specimen_date')}；报告 {primary.get('report_date')}",
            )
        )
        basis.append(
            f"病原体 {primary.get('organism')}，标本部位 {primary.get('specimen_site')}，"
            f"送检 {primary.get('specimen_date')}（见 EV-01）"
        )
        if not (primary.get("antibiotic_susceptibility") or "").strip():
            pending_items.append(
                _pending(
                    "药敏结果",
                    "检验系统 LIS",
                    "检验科微生物室",
                    f"标本 {primary.get('specimen_no') or '<SPECIMEN_REF>'} 的药敏字段为空",
                )
            )

    if not (manifest.get("encounter_ref") or "").strip():
        pending_items.append(
            _pending("住院流水号", "住院 HIS / 电子病历 EMR", "信息科", "病例主键缺失，无法跨系统绑定证据")
        )

    progress_notes = [d for d in documents if d.get("doc_type") in PROGRESS_NOTE_TYPES]
    if not progress_notes:
        pending_items.append(
            _pending("病程叙述记录", "电子病历 EMR", "临床科室经治医师", "未取到叙述型病程记录，无法定位感染灶首现段落")
        )

    if not operation:
        pending_items.append(
            _pending("手术记录", "手麻系统 OR", "手术室 / 手麻室", "缺手术记录，切口类型与危险因素无法勾选")
        )
    else:
        evidence_refs.append(
            _ref(
                "EV-04",
                "OR",
                operation.get("operation_no") or "<OPERATION_REF>",
                "operation_date / incision_type / endoscope_used / asa_score",
                f"手术 {operation.get('operation_date')}；{operation.get('incision_type')}；"
                f"内镜 {'是' if operation.get('endoscope_used') else '否'}；ASA {operation.get('asa_score')}",
            )
        )
        basis.append(
            f"手术 {operation.get('operation_date')}，切口类型 {operation.get('incision_type')}（见 EV-04）"
        )

    for order in orders:
        if order.get("order_type") == "置管":
            evidence_refs.append(
                _ref(
                    "EV-05",
                    "HIS",
                    order.get("order_no") or "<ORDER_REF>",
                    "order_type / start_at / stop_at",
                    f"{order.get('order_name') or '置管'}；置入 {order.get('start_at')}；"
                    f"拔除 {order.get('stop_at') or '未记录'}",
                )
            )
            basis.append(f"存在置管医嘱 {order.get('order_no')}（见 EV-05）")
            break

    # ---------- 感染灶首现段落（叙述型证据）----------
    onset_doc = None
    for doc in progress_notes:
        body = doc.get("body_text") or ""
        if "切口" in body and ("红肿" in body or "渗液" in body or "分泌物" in body):
            onset_doc = doc
            break
    if onset_doc is not None:
        evidence_refs.append(
            _ref(
                "EV-03",
                "EMR",
                onset_doc.get("document_id") or "<DOC_REF>",
                "body_text",
                onset_doc.get("body_text") or "",
            )
        )
        basis.append(
            f"叙述中首现感染灶表现：{onset_doc.get('doc_type')}（{onset_doc.get('authored_at')}，"
            f"见 EV-03）"
        )

    # ---------- 标本部位与叙述部位一致性 ----------
    specimen_site = (primary or {}).get("specimen_site")
    expected_site = SPECIMEN_SITE_TO_INFECTION_SITE.get(specimen_site)
    narrative_sites = {site for _, site in _narrative_sites(documents)}
    if expected_site and narrative_sites and expected_site not in narrative_sites:
        pending_items.append(
            _pending(
                "感染灶部位确认",
                "电子病历 EMR + 检验系统 LIS",
                "临床科室经治医师",
                f"标本部位为「{specimen_site}」（对应{expected_site}），"
                f"病程叙述部位为「{'、'.join(sorted(narrative_sites))}」，两者不一致，不自动纠正",
            )
        )

    # ---------- 结论草稿 ----------
    pending_blocking = [p for p in pending_items if p["blocking"]]
    summary = (
        f"已取到微生物阳性结果 {len(lis_results)} 条、病程/手术类文档 {len(documents)} 份、"
        f"医嘱 {len(orders)} 条、手术记录 {'1' if operation else '0'} 份；"
        f"证据齐备性检查发现 {len(pending_blocking)} 项待补，暂不给出判定结论。"
    )
    conclusion_draft = {
        "status": "待人工复核",
        "tendency": "暂不给判定结论（证据未齐备）" if pending_blocking else "待规则层与模型层出结论",
        "summary": summary,
        "basis": basis,
        "exclusions": ["（排除依据待判定规则层按 WS/T 857—2025 复核后填入）"],
        "disclaimer": (
            "本文件为判定说明草稿，须由医院感染管理科专职人员复核确认后方可上报；"
            "不构成诊断或治疗建议，不替代人工判定。"
        ),
    }

    evidence_summary = {
        "lis_results": len(lis_results),
        "emr_documents": len(documents),
        "his_orders": len(orders),
        "or_record": 1 if operation else 0,
        "dept": manifest.get("dept"),
        "admission_at": manifest.get("admission_at"),
        "trigger": manifest.get("trigger"),
    }

    return {
        "case_ref": case_ref,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "conclusion_draft": conclusion_draft,
        "evidence_refs": evidence_refs,
        "pending_items": pending_items,
        "evidence_summary": evidence_summary,
    }
