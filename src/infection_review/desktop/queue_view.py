"""左栏：待办队列，按 8 个业务状态分组显示脱敏主键与停留时长。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QHeaderView, QLabel, QTableView, QVBoxLayout, QWidget

from infection_review.desktop.widgets import CaseTableModel

STATUSES = (
    "候选", "取证中", "缺料挂起", "待人工复核", "已上报", "已回写", "上报失败待重试", "待人工判定"
)


class QueueView(QWidget):
    """按状态分组的待办队列；选中行发出 case_selected 信号。"""

    case_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Panel")
        layout = QVBoxLayout(self)
        header = QLabel("待办队列")
        header.setObjectName("SectionTitle")
        self.filter = QComboBox()
        self.filter.addItem("全部状态", "")
        for status in STATUSES:
            self.filter.addItem(status, status)
        self.table = QTableView()
        self.model = CaseTableModel()
        self.table.setModel(self.model)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QTableView.SelectionBehavior.SelectRows)
        self.table.doubleClicked.connect(self._on_double_click)
        self.filter.currentIndexChanged.connect(self._apply_filter)
        layout.addWidget(header)
        layout.addWidget(self.filter)
        layout.addWidget(self.table, stretch=1)
        self._all_rows: list[dict] = []

    def set_cases(self, rows: list[dict]) -> None:
        self._all_rows = sorted(rows, key=lambda item: (STATUSES.index(item.get("state", "候选")) if item.get("state") in STATUSES else 99, str(item.get("case_ref"))))
        self._apply_filter()

    def _apply_filter(self) -> None:
        status = self.filter.currentData()
        rows = [row for row in self._all_rows if not status or row.get("state") == status]
        self.model.set_rows(rows)

    def _on_double_click(self, index) -> None:
        row = self.model.rows[index.row()]
        self.case_selected.emit(str(row.get("case_ref", "")))

    def pending_count(self) -> int:
        return sum(1 for row in self._all_rows if row.get("state") != "已回写")
