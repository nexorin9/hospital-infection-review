"""证据源目录去重与四路取数输出合并。

语义改写自源仓库 ``components/agents/tool_calling.py`` 的
``_validate_and_prepare_tools``（按名去重，重复直接报错）与
``_merge_tool_outputs_into_state``（按映射把工具输出写进同一容器）。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable

from infection_review.errors import SchemaError
from infection_review.evidence.package import EvidencePackage, decode, no_output

#: 统一内部结构里每个来源的槽位键
OUTPUT_TO_STATE: dict[str, str] = {
    "manifest": "manifest",
    "lis": "lis",
    "emr": "emr",
    "his": "his",
    "or": "or",
}


@dataclass(frozen=True)
class EvidenceSource:
    name: str
    fetch: Callable[[], dict[str, Any]]

    def __post_init__(self) -> None:
        if not self.name.strip():
            raise SchemaError("证据源名称不能为空")


def validate_sources(sources: Iterable[EvidenceSource]) -> list[EvidenceSource]:
    """按名去重；重复源直接报错，不静默取最后一个。"""
    seen: dict[str, EvidenceSource] = {}
    for source in sources:
        if source.name in seen:
            raise SchemaError(f"证据源重复：{source.name}（已存在同名源，拒绝继续）")
        seen[source.name] = source
    return list(seen.values())


def merge_outputs(sources: Iterable[EvidenceSource], *, manifest: dict[str, Any] | None = None) -> EvidencePackage:
    """执行四路取数并把输出合并进同一证据包。"""
    package = EvidencePackage({"manifest": manifest or {}})
    for source in validate_sources(sources):
        target = OUTPUT_TO_STATE.get(source.name)
        if target is None:
            raise SchemaError(f"证据源 {source.name} 没有 outputs_to_state 映射")
        try:
            payload = source.fetch() or {}
        except Exception as exc:  # 取数失败写显式无输出标记，不静默降级
            package.set(target, no_output(source.name, f"取数失败：{exc}").as_dict())
            continue
        package.set(target, decode(payload))
    return package


def merge_into_package(package: EvidencePackage, results: dict[str, Any]) -> EvidencePackage:
    """把已取到的分片按映射写进证据包（不覆盖已有非空槽）。"""
    for name, payload in results.items():
        target = OUTPUT_TO_STATE.get(name)
        if target is None:
            raise SchemaError(f"未知输出槽：{name}")
        if package.has(target):
            continue
        package.set(target, decode(payload if payload is not None else no_output(name).as_dict()))
    return package
