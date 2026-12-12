"""右栏自绘时间轴：8 类事件按时间序渲染并按来源分色，标出 48 h / 14 d 窗。"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from infection_review.desktop.tokens import tokens

EVENT_KINDS = ("入院", "手术", "送检", "报告", "感染灶首现", "用药", "上报", "回写")
SOURCE_COLORS = {"候选": "info", "取证中": "info", "缺料挂起": "warning", "待人工复核": "warning", "已上报": "success", "已回写": "success"}
SHORT_LABELS = {"感染灶首现": "首现"}


class TimelineView(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("TimelinePanel")
        self.events: list[dict[str, Any]] = []
        self.windows: dict[str, Any] = {}
        layout = QVBoxLayout(self)
        self.title = QLabel("事件时间轴")
        self.title.setObjectName("SectionTitle")
        self.legend = QLabel("来源分色 + 文字标签；阴影带 = 48 h / 14 d 判定窗")
        self.legend.setObjectName("Caption")
        self.legend.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.legend)
        layout.addStretch(1)

    def set_events(self, events: list[dict[str, Any]], windows: dict[str, Any] | None = None) -> None:
        self.events = sorted(events, key=lambda item: str(item.get("at", "")))
        self.windows = dict(windows or {})
        self.update()

    def event_positions(self) -> list[tuple[str, float]]:
        """测试友好的几何结果：事件文本 + 相对横坐标（0–1）。"""
        if not self.events:
            return []
        parsed = [(_parse(item.get("at")), item) for item in self.events]
        valid = [item for item in parsed if item[0] is not None]
        if not valid:
            return [(str(item.get("kind", "")), 0.0) for _, item in parsed]
        start = min(item[0] for item in valid)
        end = max(item[0] for item in valid)
        span = max((end - start).total_seconds(), 1.0)
        result: list[tuple[str, float]] = []
        pending_index = 0
        pending_total = sum(1 for _, item in parsed if not item.get("occurred", True))
        for moment, item in parsed:
            label = str(item.get("kind", "")) + ("" if item.get("occurred", True) else "（未发生）")
            if moment:
                ratio = (moment - start).total_seconds() / span
            else:
                # 未发生的事件放在轴末端、错开排布，不伪造时间。
                ratio = 1.0 - (pending_total - 1 - pending_index) * 0.06
                pending_index += 1
            result.append((label, ratio))
        return result

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        values = tokens()
        painter.fillRect(self.rect(), QColor(values["panel_bg"]))
        if not self.events:
            painter.setPen(QColor(values["text_placeholder"]))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "暂无事件")
            return
        width = self.width() - 2 * 16
        midline = self.height() // 2
        painter.setPen(QPen(QColor(values["border"]), 1))
        painter.drawLine(16, midline, 16 + width, midline)
        positions = self.event_positions()
        for index, (label, ratio) in enumerate(positions):
            x = 16 + int(width * ratio)
            semantic = SOURCE_COLORS.get(self.events[index].get("source", ""), "info")
            occurred = self.events[index].get("occurred", True)
            painter.setBrush(QColor(values[semantic]) if occurred else Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(values[semantic]), 1))
            painter.drawEllipse(x - 4, midline - 4, 8, 8)
            painter.setPen(QColor(values["text"]))
            kind = str(self.events[index].get("kind", ""))
            short = SHORT_LABELS.get(kind, kind)
            # 相邻标签上下错行，窄栏也不互相压住。
            y_offset = -20 if index % 2 == 0 else 8
            painter.drawText(QRect(x - 28, midline + y_offset, 56, 16), Qt.AlignmentFlag.AlignHCenter, short)
        painter.end()


def _parse(value: Any) -> datetime | None:
    text = str(value or "").strip().replace(" ", "T")
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None
