"""断点快照落盘、续跑前一致性校验与损坏快照拒绝。

命名与开关语义沿用源仓库 ``haystack/core/pipeline/breakpoint.py``：
``<case_ref>_<stage>_<timestamp>.json``；快照写 ``component_visits`` /
``ordered_component_names``，续跑前必须与当前组件图一致。
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from infection_review.errors import SchemaError, StateError

REQUIRED_FIELDS = (
    "schema_version",
    "case_ref",
    "stage",
    "created_at",
    "component_visits",
    "ordered_component_names",
    "evidence_package",
    "suspend_reason",
    "pending_items",
)
SNAPSHOT_SCHEMA = "1.0"
_FILENAME = re.compile(r"^(?P<case>.+)_(?P<stage>[a-z0-9_-]+)_(?P<ts>\d{8}T\d{6})\.json$")


@dataclass(frozen=True)
class SnapshotMeta:
    case_ref: str
    stage: str
    timestamp: str
    path: Path


def save_snapshot(
    *,
    case_ref: str,
    stage: str,
    component_visits: list[str],
    ordered_component_names: list[str],
    evidence_package: dict[str, Any],
    suspend_reason: str,
    pending_items: list[dict[str, Any]],
    out_dir: str | Path = "out/snapshots",
    enabled: bool = True,
    now: datetime | None = None,
) -> Path | None:
    """落盘快照；关闭开关时返回 None。"""
    if not enabled:
        return None
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y%m%dT%H%M%S")
    path = directory / f"{case_ref}_{stage}_{stamp}.json"
    payload = {
        "schema_version": SNAPSHOT_SCHEMA,
        "case_ref": case_ref,
        "stage": stage,
        "created_at": (now or datetime.now()).isoformat(timespec="seconds"),
        "component_visits": list(component_visits),
        "ordered_component_names": list(ordered_component_names),
        "evidence_package": evidence_package,
        "suspend_reason": suspend_reason,
        "pending_items": pending_items,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load_snapshot(path: str | Path) -> dict[str, Any]:
    """读快照；JSON 非法、缺字段、组件访问序列不合法均拒绝。"""
    snapshot_path = Path(path)
    if not snapshot_path.is_file():
        raise StateError(f"快照文件不存在：{snapshot_path}")
    match = _FILENAME.match(snapshot_path.name)
    if match is None:
        raise StateError(f"快照文件名不符合 <case_ref>_<stage>_<timestamp>.json：{snapshot_path.name}")
    try:
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise StateError(f"快照 JSON 非法：{snapshot_path}（{exc}）") from exc
    if not isinstance(payload, dict):
        raise StateError(f"快照顶层必须是 JSON 对象：{snapshot_path}")
    missing = [field for field in REQUIRED_FIELDS if field not in payload]
    if missing:
        raise StateError(f"快照缺字段：{', '.join(missing)}")
    if payload["schema_version"] != SNAPSHOT_SCHEMA:
        raise StateError(f"快照版本不兼容：{payload['schema_version']}（期望 {SNAPSHOT_SCHEMA}）")
    if not isinstance(payload["component_visits"], list) or not isinstance(payload["ordered_component_names"], list):
        raise StateError("快照组件字段必须是数组")
    if payload["case_ref"] != match.group("case") or payload["stage"] != match.group("stage"):
        raise StateError("快照文件名与内容不一致")
    return payload


def validate_against_graph(snapshot: dict[str, Any], graph: list[str]) -> None:
    """组件集合与当前图不一致 → 拒绝续跑，不改台账。"""
    order = list(snapshot.get("ordered_component_names") or [])
    if set(order) != set(graph):
        raise StateError(
            "快照组件集合与当前流水线图不一致，拒绝续跑："
            f"快照 {sorted(order)} vs 当前 {sorted(graph)}"
        )
    visits = list(snapshot.get("component_visits") or [])
    if any(name not in set(graph) for name in visits):
        raise StateError(f"快照含当前图中不存在的组件访问记录：{visits}")
    if not isinstance(snapshot.get("evidence_package"), dict):
        raise SchemaError("快照证据包不是 JSON 对象")
