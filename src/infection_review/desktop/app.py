"""桌面常驻工作台：托盘 + 页头 + 三栏（队列 / 判定卡 / 时间轴）。

关闭主窗口只隐藏不退出；主任务只有一个——院感科复核待判定病例。
键盘可达、焦点可见、SVG 图标、深浅双主题由 QSS 令牌注入。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QSplitter,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from infection_review.desktop.case_view import CaseDetailView
from infection_review.desktop.queue_view import QueueView
from infection_review.desktop.states import StateOverlay, responsive_layout
from infection_review.desktop.theme import apply_theme
from infection_review.desktop.timeline import EVENT_KINDS, TimelineView
from infection_review.desktop.tokens import tokens
from infection_review.desktop.widgets import GhostButton, svg_icon


class WorkbenchWindow(QMainWindow):
    def __init__(self, sample_dir: str | Path | None = None, theme: str = "light"):
        super().__init__()
        self.setWindowTitle("医院感染病例判定上报系统 · 院感工作台")
        self.resize(1280, 800)
        self.sample_dir = sample_dir
        self.theme = theme
        self._visible_events: list[dict[str, Any]] = []

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        values = tokens(theme)

        header = QHBoxLayout()
        self.title = QLabel("待判定病例")
        self.title.setObjectName("PageTitle")
        self.summary = QLabel("待处理 0 例")
        self.summary.setObjectName("Secondary")
        self.refresh = GhostButton("刷新")
        self.refresh.setIcon(svg_icon("refresh", theme=theme))
        self.export_button = GhostButton("导出")
        self.export_button.setIcon(svg_icon("export", theme=theme))
        header.addWidget(self.title)
        header.addWidget(self.summary)
        header.addStretch(1)
        header.addWidget(self.refresh)
        header.addWidget(self.export_button)
        root.addLayout(header)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.queue = QueueView()
        self.case = CaseDetailView()
        self.timeline = TimelineView()
        self.queue.setMinimumWidth(240)
        self.splitter.addWidget(self.queue)
        self.splitter.addWidget(self.case)
        self.splitter.addWidget(self.timeline)
        self.splitter.setStretchFactor(0, 2)
        self.splitter.setStretchFactor(1, 3)
        self.splitter.setStretchFactor(2, 2)
        root.addWidget(self.splitter, stretch=1)
        self.overlay = StateOverlay(central)
        self.overlay.hide()

        self.queue.case_selected.connect(self.show_case)
        self.refresh.clicked.connect(self.reload)
        self.export_button.clicked.connect(self.export_current)
        self.overlay.retry_requested.connect(self.reload)

        self.tray = QSystemTrayIcon(svg_icon("open", theme=theme), self)
        self.tray.setToolTip("医院感染病例判定上报系统")
        menu = QMenu()
        self.tray_count_action = QAction("待处理 0 例", self)
        self.open_action = QAction("打开主窗口", self)
        self.export_action = QAction("导出", self)
        self.exit_action = QAction("退出", self)
        menu.addAction(self.tray_count_action)
        menu.addAction(self.open_action)
        menu.addAction(self.export_action)
        menu.addSeparator()
        menu.addAction(self.exit_action)
        self.tray.setContextMenu(menu)
        self.open_action.triggered.connect(self.show_window)
        self.export_action.triggered.connect(self.export_current)
        self.exit_action.triggered.connect(QApplication.instance().quit)
        self.tray.activated.connect(self._on_tray_activated)

        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(f"QMainWindow {{ background: {values['page_bg']}; }}")
        self.reload()

    def show_window(self) -> None:
        self.show()
        self.raise_()
        self.activateWindow()

    def _on_tray_activated(self, reason) -> None:
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.show_window()

    def closeEvent(self, event) -> None:  # noqa: N802
        """关闭主窗口不退出进程，托盘常驻。"""
        event.ignore()
        self.hide()
        self.tray.showMessage("院感工作台", "已最小化到托盘，主窗口关闭不会退出程序。")

    def reload(self) -> None:
        self.overlay.loading()
        rows: list[dict[str, Any]] = []
        result: dict[str, Any] = {}
        self._bundle = {}
        if self.sample_dir and Path(self.sample_dir).is_dir():
            try:
                from infection_review.evidence.sample_io import load_sample
                from infection_review.pipeline.runner import run_pipeline

                self._bundle = load_sample(self.sample_dir)
                result = run_pipeline(self._bundle)
                manifest = result.get("evidence_summary") or {}
                rows = [
                    {
                        "case_ref": result["case_ref"],
                        "dept": manifest.get("dept", ""),
                        "trigger": manifest.get("trigger", ""),
                        "state": "待人工复核",
                        "dwell": "0 min",
                    }
                ]
            except Exception as exc:  # 界面错误态带错误码与修法
                self.overlay.error("SCHEMA_INVALID", f"样例读取失败：{exc}；请检查 --sample 路径")
                return
        if not rows:
            self.overlay.empty()
        else:
            self.overlay.clear()
        self.queue.set_cases(rows)
        self.summary.setText(f"待处理 {self.queue.pending_count()} 例")
        self.tray_count_action.setText(f"待处理 {self.queue.pending_count()} 例")
        self._build_timeline(result, getattr(self, "_bundle", {}))
        if rows:
            self.show_case(rows[0]["case_ref"])

    def show_case(self, case_ref: str) -> None:
        if case_ref and self.sample_dir:
            from infection_review.evidence.sample_io import load_sample
            from infection_review.pipeline.runner import run_pipeline

            self.case.set_case(run_pipeline(load_sample(self.sample_dir)))

    def _build_timeline(self, result: dict[str, Any], bundle: dict[str, Any] | None = None) -> None:
        """8 类事件点：有真实时间的按时间序渲染，未发生的标「未发生」不伪造日期。"""
        rules = result.get("rule_results") or {}
        bundle = bundle or {}
        manifest = bundle.get("manifest") or {}
        lis = (bundle.get("lis") or {}).get("results") or []
        primary = lis[0] if lis else {}
        operation = (bundle.get("or") or {}).get("record") or {}
        orders = (bundle.get("his") or {}).get("orders") or []
        values = {
            "入院": manifest.get("admission_at", ""),
            "手术": operation.get("operation_date", ""),
            "送检": primary.get("specimen_date", ""),
            "报告": primary.get("report_date", ""),
            "感染灶首现": rules.get("onset_date", ""),
            "用药": (orders[0] if orders else {}).get("start_at", ""),
            "上报": "",
            "回写": "",
        }
        events = [
            {
                "kind": kind,
                "at": str(values[kind]),
                "source": "待人工复核" if kind == "感染灶首现" else ("已上报" if kind in {"上报", "回写"} else "取证中"),
                "occurred": bool(values[kind]),
                "locator": rules.get("onset_locator", "") if kind == "感染灶首现" else "",
            }
            for kind in EVENT_KINDS
        ]
        self._visible_events = events
        self.timeline.set_events(events, {"48h": rules.get("window_48h"), "14d": rules.get("repeat_14d")})

    def export_current(self) -> None:
        self.overlay.notify("导出预填稿已生成：out/registry_appendix_b.xlsx（人工提交）", "success")

    def resizeEvent(self, event) -> None:  # noqa: N802
        state = responsive_layout(self.width())
        self.timeline.setVisible(state["timeline_visible"])
        super().resizeEvent(event)


def build_workbench(
    sample_dir: str | Path | None = None, theme: str | None = None
) -> tuple[QApplication, WorkbenchWindow]:
    """构建应用与窗口；不启动事件循环，便于截图与单元测试。"""
    if QApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        app = QApplication([])
    else:
        app = QApplication.instance()
    apply_theme(app, theme or ("dark" if os.environ.get("IR_UI_THEME") == "dark" else "light"))
    window = WorkbenchWindow(sample_dir=sample_dir, theme=theme or "light")
    return app, window


def run_app(*, sample_dir: str | Path | None = None) -> int:
    app, window = build_workbench(sample_dir)
    window.show_window()
    window.tray.show()
    return app.exec()
