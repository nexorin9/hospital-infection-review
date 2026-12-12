"""证据引用链：每条结论必须能回指原文段落位置或记录号。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from infection_review.errors import SchemaError


@dataclass
class CitationChain:
    """按结论 id 维护引用列表。"""

    _items: dict[str, list[dict[str, Any]]] = field(default_factory=dict)

    @staticmethod
    def normalize(ref: dict[str, Any]) -> dict[str, Any]:
        required = ("ref_id", "source", "record_id", "excerpt")
        missing = [key for key in required if not str(ref.get(key) or "").strip()]
        if missing:
            raise SchemaError(f"证据引用缺字段：{', '.join(missing)}", context={"ref": ref})
        return {
            "ref_id": str(ref["ref_id"]),
            "source": str(ref["source"]),
            "record_id": str(ref["record_id"]),
            "field": str(ref.get("field", "")),
            "excerpt": str(ref["excerpt"]),
            "locator": str(ref.get("locator", "")),
        }

    def add(self, conclusion_id: str, ref: dict[str, Any]) -> None:
        normalized = self.normalize(ref)
        bucket = self._items.setdefault(conclusion_id, [])
        if any(item["ref_id"] == normalized["ref_id"] for item in bucket):
            raise SchemaError(f"引用号重复：{normalized['ref_id']}")
        bucket.append(normalized)

    def has(self, conclusion_id: str) -> bool:
        return bool(self._items.get(conclusion_id))

    def get(self, conclusion_id: str) -> list[dict[str, Any]]:
        return list(self._items.get(conclusion_id, []))

    def require(self, conclusion_id: str) -> list[dict[str, Any]]:
        refs = self.get(conclusion_id)
        if not refs:
            raise SchemaError(f"结论 {conclusion_id} 没有证据引用，不得进入判定卡")
        return refs

    def unresolved(self, conclusions: list[str]) -> list[str]:
        return [item for item in conclusions if not self.has(item)]

    def as_dict(self) -> dict[str, list[dict[str, Any]]]:
        return {key: list(value) for key, value in self._items.items()}


def build_chain(refs: list[dict[str, Any]], conclusions: list[str] | None = None) -> CitationChain:
    """把判定草稿的引用列表挂载到结论上（缺省结论 id 为 ALL）。"""
    chain = CitationChain()
    targets = conclusions or ["ALL"]
    for index, ref in enumerate(refs):
        chain.add(targets[min(index, len(targets) - 1)], ref)
    return chain
