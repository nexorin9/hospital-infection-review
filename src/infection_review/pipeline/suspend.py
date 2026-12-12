"""缺料挂起与待补项点名（缺哪项 / 哪个系统 / 找谁补）。

挂起不推进业务状态、不用默认值填充；显式无输出标记直接驱动挂起分支。
"""

from __future__ import annotations

from typing import Any

from infection_review.errors import SchemaError
from infection_review.evidence.package import EvidencePackage, is_no_output
from infection_review.evidence.snapshot import save_snapshot


def build_pending(package: EvidencePackage) -> list[dict[str, Any]]:
    """把缺项槽位翻译成院感科可执行的待补项。"""
    owners = {
        "lis": ("检验系统 LIS", "检验科微生物室", "微生物阳性结果与药敏"),
        "emr": ("电子病历 EMR", "临床科室经治医师", "叙述型病程记录"),
        "his": ("住院 HIS", "临床科室经治医师", "置管 / 抗菌药 / 激素医嘱"),
        "or": ("手麻系统 OR", "手术室 / 手麻室", "手术记录与切口类型"),
    }
    pending: list[dict[str, Any]] = []
    for slot in package.missing():
        if slot not in owners:
            continue
        system, owner, item = owners[slot]
        value = package.get(slot)
        reason = str(value.get("reason")) if is_no_output(value) and isinstance(value, dict) else "源未返回该槽"
        pending.append(
            {
                "item": item,
                "source_system": system,
                "owner": owner,
                "reason": reason,
                "blocking": True,
                "evidence_key": slot,
            }
        )
    return pending


def suspend_case(
    *,
    case_ref: str,
    package: EvidencePackage,
    component_visits: list[str],
    ordered_component_names: list[str],
    reason: str,
    pending_items: list[dict[str, Any]],
    out_dir: str = "out/snapshots",
) -> dict[str, Any]:
    """落快照并返回挂起产物；不调用任何业务状态迁移。"""
    if not pending_items:
        raise SchemaError("挂起必须有待补项，不得空挂起")
    path = save_snapshot(
        case_ref=case_ref,
        stage="suspend",
        component_visits=component_visits,
        ordered_component_names=ordered_component_names,
        evidence_package=package.to_dict(),
        suspend_reason=reason,
        pending_items=pending_items,
        out_dir=out_dir,
    )
    return {
        "status": "缺料挂起",
        "reason": reason,
        "pending_items": pending_items,
        "snapshot": str(path) if path else None,
        "state_advanced": False,
    }
