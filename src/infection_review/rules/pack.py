"""版本化规则包加载、schema 校验、YAML 往返与两版本 diff。

换判定标准只改 YAML 不改代码；规则包带 version / effective_from / effective_to，
历史病例可按当时所用版本回放。YAML 读写走 yaml_compat（PyYAML 可选）。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from infection_review.errors import SchemaError
from infection_review.yaml_compat import safe_dump, safe_load

DEFAULT_857 = "rules/ws_t_857_2025.yaml"
DEFAULT_312 = "rules/ws_t_312_2009_appendix_b.yaml"
DEFAULT_MAPPING = "rules/field_mapping.yaml"


@dataclass(frozen=True)
class RulePack:
    pack_id: str
    version: str
    effective_from: str
    effective_to: str
    data: dict[str, Any]
    source_path: Path

    def entries(self) -> dict[str, dict[str, Any]]:
        return {str(item["id"]): item for item in self.data.get("entries", []) if isinstance(item, dict) and "id" in item}

    def entry(self, entry_id: str) -> dict[str, Any]:
        try:
            return self.entries()[entry_id]
        except KeyError as exc:
            raise SchemaError(f"规则包 {self.pack_id} 缺条目 {entry_id}") from exc

    def params(self, entry_id: str) -> dict[str, Any]:
        return dict(self.entry(entry_id).get("params") or {})

    def active_on(self, day: str | date) -> bool:
        value = day.isoformat() if isinstance(day, date) else str(day)
        if self.effective_from and value < self.effective_from:
            return False
        return not (self.effective_to and value > self.effective_to)


def validate_pack(data: Any, path: Path) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise SchemaError(f"规则包顶层必须是映射：{path}")
    missing = [key for key in ("version", "pack_id", "effective_from", "entries") if key not in data]
    if missing:
        raise SchemaError(f"规则包 {path} 缺字段：{', '.join(missing)}")
    entries = data["entries"]
    if not isinstance(entries, list) or not entries:
        raise SchemaError(f"规则包 {path} 的 entries 必须是非空数组")
    for item in entries:
        if not isinstance(item, dict) or not str(item.get("id") or "").strip() or not str(item.get("statement") or "").strip():
            raise SchemaError(f"规则包 {path} 存在缺 id/statement 的条目：{item}")
    return data


def load_pack(path: str | Path = DEFAULT_857) -> RulePack:
    source = Path(path)
    if not source.is_file():
        raise SchemaError(f"规则包不存在：{source}")
    data = validate_pack(safe_load(source.read_text(encoding="utf-8")), source)
    return RulePack(
        pack_id=str(data["pack_id"]),
        version=str(data["version"]),
        effective_from=str(data["effective_from"]),
        effective_to=str(data.get("effective_to") or ""),
        data=data,
        source_path=source,
    )


def dump_pack(pack: RulePack) -> str:
    """序列化为 YAML；safe_load(dump_pack(pack)) 与原数据完全一致。"""
    return safe_dump(pack.data)


def diff_packs(old: RulePack, new: RulePack) -> dict[str, list[str]]:
    """逐条比对：判定依据增删、参数变化、生效期切换。"""
    before, after = old.entries(), new.entries()
    changes: dict[str, list[str]] = {"added": [], "removed": [], "statement_changed": [], "params_changed": [], "effective_period_changed": []}
    changes["added"].extend(sorted(set(after) - set(before)))
    changes["removed"].extend(sorted(set(before) - set(after)))
    for entry_id in sorted(set(before) & set(after)):
        if before[entry_id].get("statement") != after[entry_id].get("statement"):
            changes["statement_changed"].append(entry_id)
        if before[entry_id].get("params") != after[entry_id].get("params"):
            changes["params_changed"].append(entry_id)
    if (old.effective_from, old.effective_to) != (new.effective_from, new.effective_to):
        changes["effective_period_changed"].append(
            f"{old.effective_from}~{old.effective_to or '至今'} → {new.effective_from}~{new.effective_to or '至今'}"
        )
    return changes
