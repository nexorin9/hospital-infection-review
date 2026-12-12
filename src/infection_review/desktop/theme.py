"""QSS 主题生成（QSS 不支持 CSS 变量，用 $token 占位符在启动时注入）。

覆盖控件 ≥10：QPushButton / QLineEdit / QComboBox / QTableView / QHeaderView /
QTabBar / QScrollBar / QToolTip / QCheckBox / QProgressBar / QLabel / QFrame /
QTreeView / QMenu / QStatusBar。源码里没有裸色值。
"""

from __future__ import annotations

from PySide6.QtGui import QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from infection_review.desktop.tokens import tokens

QSS_TEMPLATE = """
QWidget {{
  background: $page_bg;
  color: $text;
  font-family: "DengXian", "Microsoft YaHei", "PingFang SC", sans-serif;
  font-size: $text_sm;
}}
QFrame#Panel, QFrame#DetailPanel, QFrame#TimelinePanel {{
  background: $panel_bg;
  border: 1px solid $border;
  border-radius: $radius;
}}
QPushButton {{
  background: $panel_bg; color: $text; border: 1px solid $border;
  border-radius: $radius; min-height: $button_height; padding: 0 $space_3;
}}
QPushButton:hover {{ background: $row_hover; }}
QPushButton:pressed {{ background: $row_selected; padding-top: 1px; }}
QPushButton:focus-visible {{ outline: 2px solid $ring; outline-offset: 2px; }}
QPushButton:disabled {{ color: $text_placeholder; background: $panel_bg; }}
QPushButton[primary="true"] {{ background: $accent; color: $panel_bg; border-color: $accent; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: $accent_hover; }}
QPushButton[primary="true"]:pressed {{ background: $accent_pressed; }}
QPushButton[danger="true"] {{ background: $danger; color: $panel_bg; border-color: $danger; }}
QLineEdit, QComboBox, QSpinBox {{
  background: $panel_bg; color: $text; border: 1px solid $border;
  border-radius: $radius_small; padding: $space_1 $space_2; min-height: $button_height;
}}
QLineEdit:focus, QComboBox:focus {{ border-color: $accent; outline: 2px solid $ring; outline-offset: 2px; }}
QLineEdit:disabled {{ color: $text_placeholder; }}
QTableView, QTreeView {{
  background: $panel_bg; color: $text; border: 1px solid $border;
  gridline-color: $border; selection-background-color: $row_selected;
}}
QTableView::item, QTreeView::item {{ padding: $space_1 $space_2; min-height: $row_height; }}
QTableView::item:hover, QTreeView::item:hover {{ background: $row_hover; }}
QHeaderView::section {{
  background: $row_hover; color: $text_secondary; border: 0;
  border-bottom: 1px solid $border; padding: $space_2; min-height: $header_height;
}}
QTabBar::tab {{ background: $panel_bg; color: $text_secondary; padding: $space_2 $space_4; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: $accent; border-bottom-color: $accent; }}
QTabBar::tab:hover {{ background: $row_hover; }}
QScrollBar:vertical {{ background: $page_bg; width: 10px; }}
QScrollBar::handle:vertical {{ background: $border; border-radius: $radius_small; }}
QScrollBar::handle:vertical:hover {{ background: $text_secondary; }}
QToolTip {{ background: $panel_bg; color: $text; border: 1px solid $border; padding: $space_1 $space_2; }}
QCheckBox {{ color: $text; spacing: $space_1; }}
QCheckBox:focus-visible {{ outline: 2px solid $ring; outline-offset: 2px; }}
QProgressBar {{ background: $row_hover; border: 1px solid $border; border-radius: $radius_small; height: 6px; text-align: center; }}
QProgressBar::chunk {{ background: $accent; border-radius: $radius_small; }}
QLabel#PageTitle {{ font-size: $text_xl; font-weight: 600; }}
QLabel#SectionTitle {{ font-size: $text_lg; font-weight: 600; }}
QLabel#Caption, QLabel#Secondary {{ color: $text_secondary; font-size: $text_xs; }}
QMenu {{ background: $panel_bg; color: $text; border: 1px solid $border; }}
QMenu::item:selected {{ background: $row_selected; }}
QStatusBar {{ background: $panel_bg; color: $text_secondary; border-top: 1px solid $border; }}
QTextBrowser {{ background: $panel_bg; color: $text; border: 1px solid $border; border-radius: $radius; }}
"""


def build_qss(theme: str = "light") -> str:
    values = tokens(theme)
    qss = QSS_TEMPLATE
    for key, value in values.items():
        qss = qss.replace(f"${key}", str(value))
    return qss


def cjk_font() -> QFont:
    """院内 Windows 落地 DengXian / 微软雅黑；offscreen 也能取到中文字形。"""
    families = set(QFontDatabase.families())
    for name in ("DengXian", "Microsoft YaHei", "SimHei", "SimSun", "Noto Sans CJK SC"):
        if name in families:
            font = QFont(name)
            font.setPointSize(9)
            return font
    font = QFont()
    font.setPointSize(9)
    return font


def apply_theme(app: QApplication, theme: str = "light") -> None:
    """跟随系统/显式主题切换；QPalette 与 QSS 同时设置。"""
    values = tokens(theme)
    app.setFont(cjk_font())
    palette = QPalette()
    from PySide6.QtGui import QColor

    palette.setColor(QPalette.Window, QColor(values["page_bg"]))
    palette.setColor(QPalette.WindowText, QColor(values["text"]))
    palette.setColor(QPalette.Base, QColor(values["panel_bg"]))
    palette.setColor(QPalette.Text, QColor(values["text"]))
    palette.setColor(QPalette.Button, QColor(values["panel_bg"]))
    palette.setColor(QPalette.ButtonText, QColor(values["text"]))
    palette.setColor(QPalette.Highlight, QColor(values["accent"]))
    app.setPalette(palette)
    app.setStyleSheet(build_qss(theme))
