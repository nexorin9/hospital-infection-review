"""界面三态、toast、破坏性二次确认与 1280 / 768 两档响应式。"""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from infection_review.desktop.tokens import tokens
from infection_review.desktop.widgets import StatePanel, ToastLabel, confirm_destructive


class StateOverlay(QWidget):
    """加载 / 空 / 错误三态浮层；错误态含错误码、修法与重试。"""

    retry_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        self.panel = StatePanel()
        self.toast = ToastLabel()
        layout.addWidget(self.panel, stretch=1)
        layout.addWidget(self.toast)
        self.panel._retry.clicked.connect(self.retry_requested.emit)
        self.hide()

    def loading(self, message: str = "正在取证与判定…") -> None:
        self.panel.show_loading(message)
        self.show()

    def empty(self) -> None:
        self.panel.show_empty()
        self.show()

    def error(self, error_code: str, fix: str) -> None:
        self.panel.show_error(error_code, fix)
        self.show()

    def clear(self) -> None:
        self.hide()

    def notify(self, message: str, kind: str = "success") -> None:
        self.toast.show_message(message, kind)

    def confirm(self, title: str, detail: str) -> bool:
        return confirm_destructive(title, detail, self)


def responsive_layout(width: int) -> dict[str, Any]:
    """1280 宽三栏并列；768 宽右栏折叠为抽屉（保留关键列）。"""
    values = tokens()
    narrow = width < 1024
    return {
        "mode": "narrow" if narrow else "wide",
        "queue_visible": True,
        "case_visible": True,
        "timeline_drawer": narrow,
        "timeline_visible": not narrow,
        "queue_min_width": 240,
        "gutter": int(values["space_4"].removesuffix("px")),
        "retained_columns": ("case_ref", "state", "dwell") if narrow else ("case_ref", "dept", "trigger", "state", "dwell"),
    }
