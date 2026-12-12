"""业务状态机：6 态 + 2 失败态。状态只由院感科推进，失败不静默改数据。"""

from __future__ import annotations

from infection_review.errors import StateError

CANDIDATE = "候选"
COLLECTING = "取证中"
SUSPENDED = "缺料挂起"
REVIEW = "待人工复核"
REPORTED = "已上报"
WRITTEN_BACK = "已回写"
RETRY = "上报失败待重试"
MANUAL = "待人工判定"

ALL_STATES = (CANDIDATE, COLLECTING, SUSPENDED, REVIEW, REPORTED, WRITTEN_BACK, RETRY, MANUAL)

TRANSITIONS: dict[str, tuple[str, ...]] = {
    CANDIDATE: (COLLECTING,),
    COLLECTING: (SUSPENDED, REVIEW, MANUAL),
    SUSPENDED: (COLLECTING,),
    REVIEW: (REPORTED, RETRY, MANUAL),
    RETRY: (REPORTED,),
    REPORTED: (WRITTEN_BACK,),
    WRITTEN_BACK: (),
    MANUAL: (COLLECTING,),
}


def can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current, ())


def require_transition(current: str, target: str) -> None:
    if not can_transition(current, target):
        raise StateError(
            f"非法状态迁移：{current} → {target}",
            context={"current": current, "target": target},
        )
