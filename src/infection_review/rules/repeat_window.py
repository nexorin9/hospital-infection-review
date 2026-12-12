"""14 天重复感染时间窗与感染事件合并。

同一患者同一部位 14 d 内再次感染按一次事件合并；部位不一致或超窗不得合并。
合并时保留两次阳性原写法、标本号与日期差作为合并证据。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from infection_review.errors import SCHEMA_INVALID, AppError
from infection_review.rules.pack import DEFAULT_857, RulePack, load_pack


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError as exc:
        raise AppError(f"日期不可解析：{value}", code=SCHEMA_INVALID) from exc


def evaluate_pair(
    first_date: Any,
    second_date: Any,
    *,
    first_site: str = "",
    second_site: str = "",
    pack: RulePack | None = None,
    entry_id: str = "R-14D",
) -> dict[str, Any]:
    """判定两次阳性是否同一次感染事件。"""
    rule_pack = pack or load_pack(DEFAULT_857)
    params = rule_pack.params(entry_id)
    days = int(params.get("days", 14))
    inclusive = bool(params.get("inclusive", True))
    first, second = _as_date(first_date), _as_date(second_date)
    delta = (second - first).days
    same_site = not first_site or not second_site or first_site == second_site
    within = delta < days or (inclusive and delta == days)
    same_event = same_site and delta >= 0 and within
    entry = rule_pack.entry(entry_id)
    if not same_site:
        status = "感染灶部位待人工确认"
    elif same_event:
        status = "同一次感染事件（合并）"
    else:
        status = "两次独立感染事件"
    return {
        "same_event": same_event,
        "status": status,
        "delta_days": delta,
        "window_days": days,
        "basis": {"entry_id": entry_id, "statement": entry["statement"]},
        "merge_evidence": {
            "delta_days": delta,
            "first_date": first.isoformat(),
            "second_date": second.isoformat(),
            "first_site": first_site,
            "second_site": second_site,
            "inclusive": inclusive,
        },
    }


def merge_events(events: list[dict[str, Any]], *, pack: RulePack | None = None) -> list[dict[str, Any]]:
    """按部位逐条聚类，保留合并证据；返回带 merge_evidence 的事件行。"""
    rule_pack = pack or load_pack(DEFAULT_857)
    clusters: list[dict[str, Any]] = []
    for event in sorted(events, key=lambda item: str(_as_date(item.get("onset_date") or item.get("specimen_date")))):
        merged = False
        for cluster in clusters:
            if cluster["infection_site"] != event.get("infection_site"):
                continue
            result = evaluate_pair(
                cluster["onset_date"],
                event.get("onset_date") or event.get("specimen_date"),
                pack=rule_pack,
            )
            if result["same_event"]:
                cluster["merged_refs"].append(event.get("case_ref") or event.get("specimen_no"))
                cluster["merge_evidence"].append(result["merge_evidence"])
                merged = True
                break
        if not merged:
            clusters.append(
                {
                    "infection_site": event.get("infection_site"),
                    "onset_date": event.get("onset_date") or event.get("specimen_date"),
                    "merged_refs": [event.get("case_ref") or event.get("specimen_no")],
                    "merge_evidence": [],
                }
            )
    return clusters
