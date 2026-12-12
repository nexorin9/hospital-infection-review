"""T42：自绘时间轴 8 类事件按时间序渲染。"""

import os

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_timeline_sorts_events_and_marks_windows(qapp):
    from infection_review.desktop.timeline import EVENT_KINDS, TimelineView

    view = TimelineView()
    events = [
        {"kind": "手术", "at": "2026-01-03T14:00:00", "source": "取证中"},
        {"kind": "入院", "at": "2026-01-01T08:00:00", "source": "取证中"},
        {"kind": "感染灶首现", "at": "2026-01-06T09:00:00", "source": "待人工复核"},
    ]
    view.set_events(events, {"48h": {"included": True}, "14d": {"same_event": False}})
    positions = view.event_positions()
    assert [item[0] for item in positions] == ["入院", "手术", "感染灶首现"]
    assert positions[0][1] == 0.0 and positions[-1][1] == 1.0
    assert set(EVENT_KINDS) == {"入院", "手术", "送检", "报告", "感染灶首现", "用药", "上报", "回写"}
    assert view.windows["48h"]["included"] is True
