"""权威实体绑定、歧义拒绝与病原体归并。

权威主键是住院流水号 encounter_id；姓名明确不作 join key。
歧义一律落「待人工确认」，不自动归并。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Iterable

#: 常见中文/英文别名 → 规范名；原写法始终保留
DEFAULT_ALIASES: dict[str, str] = {
    "金黄色葡萄球菌": "金黄色葡萄球菌",
    "金葡菌": "金黄色葡萄球菌",
    "MRSA": "金黄色葡萄球菌",
    "耐甲氧西林金葡": "金黄色葡萄球菌",
    "大肠埃希菌": "大肠埃希菌",
    "大肠杆菌": "大肠埃希菌",
    "E.coli": "大肠埃希菌",
    "肺炎克雷伯菌": "肺炎克雷伯菌",
    "肺克": "肺炎克雷伯菌",
}

#: 标本部位 → 感染灶部位（粗对照；正式附录 A 分类由规则包给出）
SITE_HINTS: dict[str, str] = {
    "尿液": "泌尿道",
    "痰液": "呼吸道",
    "血液": "血流",
    "切口分泌物": "手术切口",
    "伤口分泌物": "手术切口",
    "脑脊液": "中枢神经系统",
}


@dataclass
class BindingResult:
    encounter_id: str
    status: str
    evidence: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    canonical_pathogens: list[str] = field(default_factory=list)
    merged_events: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "encounter_id": self.encounter_id,
            "status": self.status,
            "evidence": list(self.evidence),
            "reasons": list(self.reasons),
            "canonical_pathogens": list(self.canonical_pathogens),
            "merged_events": list(self.merged_events),
        }


def _as_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "")[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _collect_encounter_ids(bundle: dict[str, Any]) -> dict[str, list[str]]:
    """返回 {住院流水号: [证据来源...]}；姓名不参与。"""
    found: dict[str, list[str]] = {}

    def add(value: Any, source: str) -> None:
        if isinstance(value, str) and value.strip() and not value.startswith("<"):
            found.setdefault(value.strip(), []).append(source)

    manifest = bundle.get("manifest") or {}
    for key in ("encounter_id", "encounter_ref", "住院流水号"):
        add(manifest.get(key), f"manifest.{key}")
    for result in (bundle.get("lis") or {}).get("results") or []:
        add(result.get("encounter_id"), "LIS")
    for doc in (bundle.get("emr") or {}).get("documents") or []:
        add(doc.get("encounter_id"), "EMR")
    for order in (bundle.get("his") or {}).get("orders") or []:
        add(order.get("encounter_id"), "HIS")
    record = (bundle.get("or") or {}).get("record") or {}
    add(record.get("encounter_id"), "OR")
    return found


def bind_encounter(bundle: dict[str, Any]) -> BindingResult:
    """按住院流水号绑定；同号多次住院或跨源流水号不一致都拒绝自动归并。"""
    found = _collect_encounter_ids(bundle)
    manifest = bundle.get("manifest") or {}
    primary = str(
        manifest.get("encounter_id") or manifest.get("encounter_ref") or manifest.get("住院流水号") or ""
    ).strip()
    if not found:
        return BindingResult(
            encounter_id=primary or "<ENCOUNTER_REF>",
            status="待人工确认",
            reasons=["未找到住院流水号，姓名不作 join key，拒绝自动绑定"],
        )
    if len(found) > 1:
        return BindingResult(
            encounter_id=primary or sorted(found)[0],
            status="待人工确认",
            evidence=[f"{key}←{'/'.join(sources)}" for key, sources in sorted(found.items())],
            reasons=["同一病例出现多个住院流水号（含同住院号多次住院），拒绝自动归并"],
        )
    encounter_id = next(iter(found))
    if primary and primary != encounter_id:
        return BindingResult(
            encounter_id=encounter_id,
            status="待人工确认",
            evidence=[f"manifest={primary}", f"证据源={encounter_id}"],
            reasons=["清单住院流水号与证据源不一致，拒绝自动归并"],
        )
    return BindingResult(
        encounter_id=encounter_id,
        status="已绑定",
        evidence=[f"{encounter_id} ← {'/'.join(found[encounter_id])}"],
    )


def canonical_organism(name: str, aliases: dict[str, str] | None = None) -> str:
    table = aliases or DEFAULT_ALIASES
    return table.get(str(name).strip(), str(name).strip())


def merge_pathogens(
    results: Iterable[dict[str, Any]], *, aliases: dict[str, str] | None = None, window_days: int = 14
) -> list[dict[str, Any]]:
    """同住院 + 同规范病原体 + 14 d 内的多次阳性合并为一次感染事件。

    合并项保留两次阳性原写法、标本号与日期差，绝不只留结果不留依据。
    """
    buckets: dict[str, list[dict[str, Any]]] = {}
    for item in results:
        canonical = canonical_organism(str(item.get("organism") or ""), aliases)
        buckets.setdefault(canonical, []).append(item)

    events: list[dict[str, Any]] = []
    for canonical, items in sorted(buckets.items()):
        ordered = sorted(items, key=lambda item: str(_as_date(item.get("specimen_date")) or date.min))
        clusters: list[list[dict[str, Any]]] = []
        for item in ordered:
            current_date = _as_date(item.get("specimen_date"))
            if clusters and current_date is not None:
                anchor = _as_date(clusters[-1][0].get("specimen_date"))
                if anchor is not None and 0 <= (current_date - anchor).days <= window_days:
                    clusters[-1].append(item)
                    continue
            clusters.append([item])
        for cluster in clusters:
            dates = [_as_date(item.get("specimen_date")) for item in cluster]
            delta = (max(d for d in dates if d) - min(d for d in dates if d)).days if all(dates) else None
            events.append(
                {
                    "canonical_organism": canonical,
                    "specimen_date": str(min(d for d in dates if d)) if all(dates) else None,
                    "original_names": [str(item.get("organism") or "") for item in cluster],
                    "specimen_refs": [str(item.get("specimen_no") or "") for item in cluster],
                    "merge_evidence": {
                        "window_days": window_days,
                        "date_delta_days": delta,
                        "rule": "同住院 + 同病原体 + 14 d 内阳性合并为一次感染事件",
                    },
                    "merged": len(cluster) > 1,
                }
            )
    return events


def detect_site_mismatch(specimen_site: str, narrative_sites: Iterable[str]) -> dict[str, Any]:
    """标本部位与感染灶部位不一致 → 待人工确认，不自动纠正。"""
    expected = SITE_HINTS.get(str(specimen_site))
    sites = sorted({str(site) for site in narrative_sites if str(site)})
    mismatch = bool(expected and sites and expected not in sites)
    return {
        "status": "感染灶部位待人工确认" if mismatch else "一致",
        "specimen_site": specimen_site,
        "expected_site": expected,
        "narrative_sites": sites,
        "auto_corrected": False,
    }
