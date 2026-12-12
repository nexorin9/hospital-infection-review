"""T42：待办队列按状态分组、脱敏主键与停留时长。"""

import os

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_queue_groups_by_status_and_filters(qapp):
    from infection_review.desktop.queue_view import STATUSES, QueueView

    view = QueueView()
    view.set_cases([
        {"case_ref": "C-2", "state": "已回写", "dept": "外科", "trigger": "LIS", "dwell": "1 h"},
        {"case_ref": "C-1", "state": "缺料挂起", "dept": "内科", "trigger": "LIS", "dwell": "3 h"},
        {"case_ref": "C-3", "state": "待人工复核", "dept": "外科", "trigger": "人工", "dwell": "2 h"},
    ])
    assert view.pending_count() == 2
    assert [row["case_ref"] for row in view.model.rows] == ["C-1", "C-3", "C-2"]
    view.filter.setCurrentIndex(STATUSES.index("缺料挂起") + 1)
    assert [row["case_ref"] for row in view.model.rows] == ["C-1"]
