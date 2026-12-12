"""证据包 → 三份产物 / 上报报文的逐字段映射表与缺失字段定位。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from infection_review.rules.pack import DEFAULT_MAPPING, RulePack, load_pack


def _lookup(data: dict[str, Any], dotted: str) -> Any:
    current: Any = data
    for raw in dotted.split("."):
        if raw.endswith("[0]"):
            raw = raw[:-3]
            if isinstance(current, dict):
                current = (current.get(raw) or [None])[0]
        elif isinstance(current, dict):
            current = current.get(raw)
        else:
            return None
    return current


def map_fields(
    evidence: dict[str, Any],
    *,
    pack: RulePack | None = None,
    mapping_path: str | Path = DEFAULT_MAPPING,
) -> dict[str, Any]:
    """返回逐字段映射结果；缺失字段定位到证据包键并给出取数系统提示。"""
    rule_pack = pack or load_pack(mapping_path)
    rows: list[dict[str, Any]] = []
    for item in rule_pack.data.get("mappings", []):
        value = _lookup(evidence, str(item["evidence_key"]))
        missing = value in (None, "", [], {})
        rows.append(
            {
                "target": item["target"],
                "evidence_key": item["evidence_key"],
                "source_system": item["source_system"],
                "value": value,
                "missing": missing,
                "hint": "" if not missing else f"从 {item['source_system']} 补 {item['evidence_key']}",
            }
        )
    return {"rows": rows, "missing": [row for row in rows if row["missing"]], "count": len(rows)}


def to_payload(evidence: dict[str, Any]) -> dict[str, Any]:
    """拍平成可直接按点路径查询的证据字典（供映射与校验复用）。"""
    return json.loads(json.dumps(evidence, ensure_ascii=False))
