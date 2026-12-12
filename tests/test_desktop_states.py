"""T43：三态/toast/二次确认与 1280 / 768 两档响应式。"""

import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_overlay_three_states_and_toast(qapp):
    from infection_review.desktop.states import StateOverlay

    overlay = StateOverlay()
    overlay.loading()
    assert overlay.panel._title.text() == "加载中"
    overlay.empty()
    assert overlay.panel._title.text() == "暂无数据"
    overlay.error("MODEL_UNAVAILABLE", "检查模型端点后重试")
    assert "MODEL_UNAVAILABLE" in overlay.panel._title.text()
    overlay.notify("已上报", "success")
    assert overlay.toast.text() == "已上报"


def test_responsive_two_widths(qapp):
    from infection_review.desktop.states import responsive_layout

    wide = responsive_layout(1280)
    narrow = responsive_layout(768)
    assert wide["mode"] == "wide" and wide["timeline_visible"] is True
    assert narrow["mode"] == "narrow" and narrow["timeline_drawer"] is True
    assert narrow["timeline_visible"] is False
    assert narrow["retained_columns"] == ("case_ref", "state", "dwell")


def test_window_close_hides_and_tray_actions(qapp):
    from infection_review.desktop.app import build_workbench

    app, window = build_workbench(sample_dir=SAMPLE)
    assert window.width() >= 1200
    assert window.splitter.count() == 3
    actions = [action.text() for action in window.tray.contextMenu().actions()]
    assert any("待处理" in text for text in actions)
    assert "打开主窗口" in actions and "导出" in actions and "退出" in actions
    window.show()
    window.close()
    assert window.isHidden()
    window.open_action.trigger()
    assert not window.isHidden()
