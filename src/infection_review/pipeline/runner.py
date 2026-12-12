"""判定主路径 runner：证据包 → 闸门 → 调度 → 规则 → 判定草稿。

单例流水线共用同一条判定路径：离线样例、快照续跑、批处理都调它。
缺料时走挂起分支并落快照；模型输出永远是草稿，冲突以规则为准并标红。
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from infection_review.cards.arbitration import arbitrate
from infection_review.cards.judge_card import build_judge_card
from infection_review.cards.mapping import map_fields
from infection_review.cards.registry import build_registry
from infection_review.cards.report_card import build_report_card
from infection_review.evidence.binding import bind_encounter, detect_site_mismatch, merge_pathogens
from infection_review.evidence.package import EvidencePackage, decode
from infection_review.evidence.snapshot import load_snapshot, validate_against_graph
from infection_review.pipeline.draft import build_draft
from infection_review.pipeline.gates import RULES_COMPONENT, can_component_run
from infection_review.pipeline.scheduler import schedule_layers
from infection_review.pipeline.suspend import build_pending, suspend_case
from infection_review.rules.classification import classify_site, relation, risk_factors
from infection_review.rules.fields import validate_fields
from infection_review.rules.repeat_window import evaluate_pair
from infection_review.rules.window import evaluate_48h

PIPELINE_COMPONENTS = ["intake", "merge", "gates", "rules", "card"]
DEPENDENCIES: dict[str, list[str]] = {
    "intake": [],
    "merge": ["intake"],
    "gates": ["merge"],
    "rules": ["gates"],
    "card": ["rules"],
}
_POST_OP_DAYS = re.compile(r"术后第\s*(\d+)\s*天")
_NARRATIVE_SITES = ("切口", "泌尿道", "肺部", "血流", "脑膜")


def _parse_dt(value: Any) -> datetime | None:
    text = str(value or "").strip().replace(" ", "T")
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def infer_onset(bundle: dict[str, Any]) -> tuple[str, str]:
    """从叙述型病程定位感染灶首现日期并回指原文段落；找不到则用送检日。"""
    manifest = bundle.get("manifest") or {}
    admission = _parse_dt(manifest.get("admission_at"))
    documents = (bundle.get("emr") or {}).get("documents") or []
    for doc in documents:
        body = str(doc.get("body_text") or "")
        if not any(site in body for site in _NARRATIVE_SITES):
            continue
        locator = f"{doc.get('document_id', '<DOC_REF>')}:{doc.get('section', '')}"
        match = _POST_OP_DAYS.search(body)
        if match and admission:
            operation = (bundle.get("or") or {}).get("record") or {}
            base = _parse_dt(operation.get("operation_date")) or admission
            onset = base + timedelta(days=int(match.group(1)))
            return onset.date().isoformat(), locator
        authored = _parse_dt(doc.get("authored_at"))
        if authored:
            return authored.date().isoformat(), locator
    lis = (bundle.get("lis") or {}).get("results") or []
    specimen = str((lis[0] if lis else {}).get("specimen_date") or "")[:10]
    return specimen, "LIS:specimen_date（无叙述型首现段落，须人工复核）"


def _rule_stage(bundle: dict[str, Any], package: EvidencePackage, draft: dict[str, Any]) -> dict[str, Any]:
    """规则层：48 h / 14 d / 附录 A / 危险因素 / 必填校验。"""
    manifest = bundle.get("manifest") or {}
    admission = manifest.get("admission_at", "")
    onset_date, locator = infer_onset(bundle)
    onset_at = f"{onset_date}T12:00:00" if onset_date else ""
    window = evaluate_48h(admission, onset_at) if onset_at else None
    documents = (bundle.get("emr") or {}).get("documents") or []
    narrative_text = " ".join(str(doc.get("body_text") or "") for doc in documents)
    site = classify_site(narrative_text, locator=locator)
    lis_results = (bundle.get("lis") or {}).get("results") or []
    pathogen_events = merge_pathogens(lis_results)
    repeat = None
    if len(lis_results) >= 2:
        repeat = evaluate_pair(
            lis_results[0].get("specimen_date", ""),
            lis_results[-1].get("specimen_date", ""),
            first_site=str((lis_results[0] or {}).get("specimen_site") or ""),
            second_site=str((lis_results[-1] or {}).get("specimen_site") or ""),
        )
    orders = (bundle.get("his") or {}).get("orders") or []
    operation = (bundle.get("or") or {}).get("record") or {}
    risk = risk_factors(orders, operation, [str(manifest.get("underlying_disease") or "")])
    rel = relation(complication_hint=str(manifest.get("underlying_disease") or ""))
    first_lis = lis_results[0] if lis_results else {}
    mismatch = detect_site_mismatch(
        str(first_lis.get("specimen_site") or ""),
        [site["infection_site"]] if site["infection_site"] != "待人工确认" else [],
    )
    evidence_flat = package.to_dict() | {
        "rules": {"infection_site": site["infection_site"], "onset_date": onset_date}
    }
    field_check = validate_fields(evidence_flat)
    included = bool(window and window["included"])
    verdict = "待人工复核"
    if field_check["issues"]:
        verdict = "判不出（必填字段缺失）"
    elif not included:
        verdict = "非医院感染（48 h 窗内）"
    elif mismatch["status"] == "感染灶部位待人工确认":
        verdict = "待人工复核（感染灶部位待确认）"
    exclusions: list[str] = []
    if not included:
        exclusions.append("感染灶首现早于入院 48 h 临界，不计入医院感染")
    if mismatch["status"] == "感染灶部位待人工确认":
        exclusions.append("标本部位与叙述部位不一致，不自动纠正，须人工确认")
    return {
        "onset_date": onset_date,
        "onset_locator": locator,
        "window_48h": window or {},
        "repeat_14d": repeat or {},
        "site": site,
        "pathogen_events": pathogen_events,
        "risk_factors": risk,
        "relation": rel,
        "site_mismatch": mismatch,
        "field_check": field_check,
        "verdict": verdict,
        "tendency": verdict,
        "basis": [window["basis"]["statement"]] if window else [],
        "exclusions": exclusions,
        "infection_diagnosis": f"{site['infection_site']}（{first_lis.get('organism', '病原体待确认')}）",
        "mapping": map_fields(evidence_flat),
        "report_card": build_report_card(evidence_flat, {"onset_date": onset_date, "site": site, "relation": rel, "risk_factors": risk}),
        "registry": build_registry(evidence_flat, {"onset_date": onset_date, "site": site, "relation": rel, "risk_factors": risk}),
    }


def _assemble(
    *,
    bundle: dict[str, Any],
    package: EvidencePackage,
    draft: dict[str, Any],
    component_visits: list[str],
    resumed: bool = False,
    model_result: dict[str, Any] | None = None,
    out_dir: str = "out/snapshots",
) -> dict[str, Any]:
    rules = _rule_stage(bundle, package, draft)
    conflict = arbitrate(rules, model_result)
    card = build_judge_card(
        case_ref=draft["case_ref"],
        draft=draft,
        rule_results=rules,
        arbitration=conflict,
    )
    result = dict(draft)
    result.update(
        {
            "rule_results": rules,
            "judge_card": card,
            "arbitration": conflict,
            "component_visits": component_visits,
            "scheduler_layers": schedule_layers(DEPENDENCIES),
            "resumed": resumed,
            "binding": bind_encounter(bundle).as_dict(),
        }
    )
    result["conclusion_draft"] = dict(draft["conclusion_draft"])
    result["conclusion_draft"]["rule_verdict"] = rules["verdict"]
    result["conclusion_draft"]["status"] = conflict["final"] if conflict["conflicts"] else (
        "待人工复核" if rules["verdict"].startswith("待人工复核") else draft["conclusion_draft"]["status"]
    )
    return result


def run_pipeline(
    bundle: dict[str, Any],
    *,
    model_result: dict[str, Any] | None = None,
    out_dir: str = "out/snapshots",
    triggered: bool = True,
) -> dict[str, Any]:
    """单例主路径。缺证据 → 挂起 + 快照；齐备 → 规则 + 卡片。"""
    package = EvidencePackage.from_bundle(bundle)
    case_ref = str((bundle.get("manifest") or {}).get("case_ref") or "<CASE_REF>")
    visits = ["intake", "merge"]
    gate = can_component_run(RULES_COMPONENT, package, triggered=triggered)
    visits.append("gates")
    draft = build_draft(bundle)
    if not gate.runnable:
        pending = build_pending(package) + draft.get("pending_items", [])
        suspension = suspend_case(
            case_ref=case_ref,
            package=package,
            component_visits=visits,
            ordered_component_names=PIPELINE_COMPONENTS,
            reason=gate.reason,
            pending_items=pending,
            out_dir=out_dir,
        )
        result = dict(draft)
        result.update({"suspension": suspension, "status": "缺料挂起", "component_visits": visits})
        result["pending_items"] = pending
        return result
    return _assemble(
        bundle=bundle,
        package=package,
        draft=draft,
        component_visits=visits + ["rules", "card"],
        model_result=model_result,
        out_dir=out_dir,
    )


def resume_from_snapshot(
    snapshot_path: str | Path,
    *,
    updated_bundle: dict[str, Any] | None = None,
    model_result: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """补齐证据后从快照续跑：只重跑缺失阶段，结论与一次跑完一致。"""
    snapshot = load_snapshot(snapshot_path)
    validate_against_graph(snapshot, PIPELINE_COMPONENTS)
    package = EvidencePackage.from_bundle(snapshot["evidence_package"])
    bundle = dict(snapshot["evidence_package"])
    if updated_bundle:
        # 只覆盖快照里缺失的槽位；已完成的取数步骤不重跑。
        for slot in package.missing():
            if slot in updated_bundle:
                package.set(slot, decode(updated_bundle[slot]))
                bundle[slot] = updated_bundle[slot]
    draft = build_draft(bundle)
    return _assemble(
        bundle=bundle,
        package=package,
        draft=draft,
        component_visits=list(snapshot["component_visits"]) + ["rules", "card"],
        resumed=True,
        model_result=model_result,
    )
