"""48 小时判定窗引擎：入院 48 h 以后发生的感染才计入。

临界规则来自规则包（可被版本覆盖）；代码只做解析与比较，不硬编码标准原文。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from infection_review.errors import SCHEMA_INVALID, AppError
from infection_review.rules.pack import DEFAULT_857, RulePack, load_pack


def _parse(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    text = str(value or "").strip()
    if not text:
        raise AppError("时间为空，无法判定 48 h 窗", code=SCHEMA_INVALID)
    if len(text) == 10:
        text += "T00:00:00"
    try:
        return datetime.fromisoformat(text)
    except ValueError as exc:
        raise AppError(f"时间格式不可解析：{value}", code=SCHEMA_INVALID) from exc


def evaluate_48h(
    admission_at: Any,
    onset_at: Any,
    *,
    pack: RulePack | None = None,
    entry_id: str = "R-48H",
) -> dict[str, Any]:
    """返回结构化三元组（是否计入 | 依据条文 | 与临界的时间差）。"""
    rule_pack = pack or load_pack(DEFAULT_857)
    params = rule_pack.params(entry_id)
    hours = float(params.get("hours", 48))
    inclusive = bool(params.get("inclusive", True))
    admitted, onset = _parse(admission_at), _parse(onset_at)
    boundary = admitted + timedelta(hours=hours)
    delta_minutes = (onset - boundary).total_seconds() / 60
    included = delta_minutes > 0 or (inclusive and delta_minutes == 0)
    entry = rule_pack.entry(entry_id)
    return {
        "included": included,
        "verdict": "计入医院感染" if included else "非医院感染（48 h 窗内）",
        "basis": {
            "entry_id": entry_id,
            "statement": entry["statement"],
            "doc_no": (entry.get("basis") or {}).get("doc_no", ""),
        },
        "delta_minutes": delta_minutes,
        "boundary_at": boundary.isoformat(timespec="minutes"),
        "onset_at": onset.isoformat(timespec="minutes"),
        "local_time_note": "跨零点按住院日/手术日推进，均以本地时间解析",
    }
