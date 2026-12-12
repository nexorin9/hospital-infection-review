"""基础组件：按钮 / 徽标 / 输入 / 表格四态 / 空态 / 加载态 / 错误态 / toast / 二次确认。

图标用内联 SVG（QSvgRenderer），不用 emoji、不用 PNG 缩放；颜色全部来自 token。
"""

from __future__ import annotations

from PySide6.QtCore import QAbstractTableModel, QByteArray, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from infection_review.desktop.tokens import SEMANTIC_STATUS, tokens

ICONS = {
    "open": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"><path d="M4 6h16v12H4z"/><path d="M4 10h16"/></svg>',
    "export": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"><path d="M12 3v12M7 10l5 5 5-5M5 21h14"/></svg>',
    "exit": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"><path d="M10 4H5v16h5M14 8l4 4-4 4M9 12h9"/></svg>',
    "refresh": '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"><path d="M20 12a8 8 0 1 1-2-5.3M20 4v5h-5"/></svg>',
}


def svg_icon(name: str, *, theme: str = "light") -> QIcon:
    """把内联 SVG 渲染成 QIcon（不落盘、不依赖外部图标包）。"""
    values = tokens(theme)
    svg = ICONS.get(name, ICONS["open"]).format(color=values["accent"])
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(16, 16)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


class PrimaryButton(QPushButton):
    """主按钮：一屏最多一个；四态由 QSS 的 [primary] 选择器承载。"""

    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setProperty("primary", True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class GhostButton(QPushButton):
    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class StatusBadge(QWidget):
    """状态徽标：颜色 + 文字双通道，色盲用户可读。"""

    def __init__(self, state: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.state = state
        self._dot = QLabel("●")
        self._text = QLabel(state)
        self._text.setObjectName("Caption")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self._dot)
        layout.addWidget(self._text)
        self.set_state(state)

    def set_state(self, state: str) -> None:
        self.state = state
        values = tokens()
        semantic = SEMANTIC_STATUS.get(state, "info")
        self._dot.setStyleSheet(f"color: {values[semantic]};")
        self._text.setText(state)


class StatePanel(QWidget):
    """加载 / 空 / 错误三态占位；错误态带错误码 + 修法 + 重试按钮。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.stack = QVBoxLayout(self)
        self._title = QLabel("")
        self._title.setObjectName("SectionTitle")
        self._message = QLabel("")
        self._message.setObjectName("Secondary")
        self._message.setWordWrap(True)
        self._progress = QProgressBar()
        self._retry = GhostButton("重试")
        self._retry.hide()
        self.stack.addWidget(self._title)
        self.stack.addWidget(self._message)
        self.stack.addWidget(self._progress)
        self.stack.addWidget(self._retry)
        self.show_empty()

    def show_loading(self, message: str = "正在取证与判定…") -> None:
        self._title.setText("加载中")
        self._message.setText(message)
        self._progress.show()
        self._retry.hide()

    def show_empty(self, message: str = "暂无待判定病例，可先体检 LIS 阳性结果。") -> None:
        self._title.setText("暂无数据")
        self._message.setText(message)
        self._progress.hide()
        self._retry.hide()

    def show_error(self, error_code: str, fix: str) -> None:
        self._title.setText(f"加载失败（{error_code}）")
        self._message.setText(fix)
        self._progress.hide()
        self._retry.show()


class ToastLabel(QLabel):
    """同时最多一个 toast，4 秒自动消失。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Caption")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hide()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)

    def show_message(self, message: str, kind: str = "info") -> None:
        values = tokens()
        self.setText(message)
        self.setStyleSheet(
            f"background: {values[kind + '_bg']}; color: {values[kind]}; "
            f"border: 1px solid {values[kind]}; border-radius: {values['radius']}; padding: {values['space_2']};"
        )
        self.show()
        self.raise_()
        self._timer.start(4000)


def confirm_destructive(title: str, detail: str, parent: QWidget | None = None) -> bool:
    """破坏性操作（撤回上报 / 批量重传）二次确认。"""
    result = QMessageBox.warning(
        parent,
        title,
        detail + "\n\n此操作会改变业务事实，请确认已获院感科授权。",
        QMessageBox.StandardButton.Cancel | QMessageBox.StandardButton.Ok,
    )
    return result == QMessageBox.StandardButton.Ok


class CaseTableModel(QAbstractTableModel):
    """表格用 QTableView + QAbstractTableModel，不逐格塞 QTableWidgetItem。"""

    HEADERS = ("脱敏病例号", "科室", "触发来源", "状态", "停留时长")

    def __init__(self, rows: list[dict] | None = None, parent=None):
        super().__init__(parent)
        self.rows = list(rows or [])

    def rowCount(self, parent=None) -> int:  # noqa: N802
        return len(self.rows)

    def columnCount(self, parent=None) -> int:  # noqa: N802
        return len(self.HEADERS)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.HEADERS[section]
        return None

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):  # noqa: N802
        if not index.isValid() or role != Qt.ItemDataRole.DisplayRole:
            return None
        row = self.rows[index.row()]
        keys = ("case_ref", "dept", "trigger", "state", "dwell")
        return row.get(keys[index.column()], "")

    def set_rows(self, rows: list[dict]) -> None:
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()


__all__ = [
    "PrimaryButton", "GhostButton", "StatusBadge", "StatePanel", "ToastLabel",
    "confirm_destructive", "CaseTableModel", "svg_icon", "QTableView", "QLineEdit", "QColor",
]
