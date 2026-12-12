"""T40：基础组件四态、SVG 图标、三态占位与 toast。"""

import os

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app


def test_button_states_and_badge(qapp):
    from infection_review.desktop.widgets import GhostButton, PrimaryButton, StatusBadge

    primary = PrimaryButton("确认上报")
    ghost = GhostButton("重试")
    assert primary.property("primary") is True
    primary.setEnabled(False)
    assert primary.isEnabled() is False
    ghost.setEnabled(True)
    badge = StatusBadge("待人工复核")
    assert badge.state == "待人工复核" and badge._text.text() == "待人工复核"


def test_svg_icon_not_emoji(qapp):
    from infection_review.desktop.widgets import svg_icon

    icon = svg_icon("export")
    assert not icon.isNull()


def test_state_panel_and_toast(qapp):
    from infection_review.desktop.widgets import StatePanel, ToastLabel

    panel = StatePanel()
    panel.show_loading()
    assert panel._progress.isVisible() or panel._progress.isHidden() is False
    panel.show_empty()
    assert panel._title.text() == "暂无数据"
    panel.show_error("TIMEOUT", "检查 LIS 端点后重试")
    assert "TIMEOUT" in panel._title.text() and panel._retry.isHidden() is False
    toast = ToastLabel()
    toast.show_message("已挂起", "warning")
    assert toast.text() == "已挂起" and not toast.isHidden()
