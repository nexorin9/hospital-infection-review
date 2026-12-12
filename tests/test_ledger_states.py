"""T9：6 态 + 2 失败态迁移全覆盖，非法迁移不改数据。"""

import pytest

from infection_review.errors import StateError
from infection_review.ledger import db
from infection_review.ledger.states import ALL_STATES, can_transition, require_transition


def test_all_states_defined():
    assert len(ALL_STATES) == 8
    for state in ALL_STATES:
        assert isinstance(state, str) and state


def test_legal_paths():
    assert can_transition("候选", "取证中")
    assert can_transition("取证中", "缺料挂起")
    assert can_transition("缺料挂起", "取证中")
    assert can_transition("取证中", "待人工复核")
    assert can_transition("待人工复核", "已上报")
    assert can_transition("已上报", "已回写")
    assert can_transition("待人工复核", "上报失败待重试")
    assert can_transition("待人工复核", "待人工判定")


def test_illegal_transition_does_not_change_data(tmp_path):
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "C-1")
    db.set_state_direct(conn, "C-1", "待人工复核")
    before = db.get_case(conn, "C-1")
    with pytest.raises(StateError, match="非法状态迁移"):
        db.transition(conn, "C-1", "已回写")
    assert db.get_case(conn, "C-1") == before


def test_legal_transition_updates(tmp_path):
    conn = db.connect(tmp_path / "ledger.sqlite3")
    db.enqueue_case(conn, "C-2")
    assert db.get_case(conn, "C-2")["state"] == "候选"
    db.transition(conn, "C-2", "取证中")
    assert db.get_case(conn, "C-2")["state"] == "取证中"


def test_require_transition_raises():
    with pytest.raises(StateError):
        require_transition("候选", "已回写")
