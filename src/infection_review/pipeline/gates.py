"""判定组件两道闸门：必填输入齐备 + 收到触发。

语义改写自源仓库 ``haystack/core/pipeline/component_checks.py::can_component_run()``。
缺槽时组件不运行，并显式列出待补项；不用默认值填充。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from infection_review.evidence.package import EvidencePackage


@dataclass(frozen=True)
class ComponentSpec:
    name: str
    required_slots: tuple[str, ...]
    trigger_required: bool = True


@dataclass(frozen=True)
class GateResult:
    runnable: bool
    component: str
    missing: tuple[str, ...]
    reason: str

    def as_dict(self) -> dict[str, Any]:
        return {"runnable": self.runnable, "component": self.component, "missing": list(self.missing), "reason": self.reason}


def can_component_run(spec: ComponentSpec, package: EvidencePackage, *, triggered: bool = True) -> GateResult:
    """两道门都过才运行；缺项与未触发分别给明确原因。"""
    missing = tuple(slot for slot in spec.required_slots if not package.has(slot))
    if missing:
        return GateResult(False, spec.name, missing, f"必填槽缺失：{', '.join(missing)}")
    if spec.trigger_required and not triggered:
        return GateResult(False, spec.name, (), "未收到触发信号，组件不运行")
    return GateResult(True, spec.name, (), "两道闸门通过")


RULES_COMPONENT = ComponentSpec("rules", ("manifest", "lis", "emr", "or"))
CARD_COMPONENT = ComponentSpec("card", ("manifest", "lis"), trigger_required=False)
