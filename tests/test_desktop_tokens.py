"""T40：设计 token 与 QSS 覆盖清单（令牌先行，源码不散落裸色值）。"""

import re
from pathlib import Path

from infection_review.desktop.theme import build_qss
from infection_review.desktop.tokens import DARK, LIGHT, SEMANTIC_STATUS, tokens

ROOT = Path(__file__).resolve().parents[1]


def test_token_tables_match_baseline():
    assert LIGHT["page_bg"] == "#F7F8F8"
    assert LIGHT["panel_bg"] == "#FFFFFF"
    assert LIGHT["border"] == "#E3E7EA"
    assert LIGHT["accent"] == "#175CD3"
    assert LIGHT["danger"] == "#B42318"
    assert LIGHT["warning"] == "#B54708"
    assert LIGHT["success"] == "#067647"
    assert LIGHT["space_2"] == "8px"
    assert LIGHT["text_base"] == "14px"
    assert DARK["page_bg"] != LIGHT["page_bg"]
    assert set(SEMANTIC_STATUS) >= {"待人工复核", "已回写", "上报失败待重试"}


def test_qss_covers_required_widgets_and_has_no_raw_hex():
    qss = build_qss("light")
    required = ["QPushButton", "QLineEdit", "QComboBox", "QTableView", "QHeaderView", "QTabBar", "QScrollBar", "QToolTip", "QCheckBox", "QProgressBar"]
    assert all(widget in qss for widget in required)
    assert "$" not in qss
    assert build_qss("dark") != qss


def test_widget_sources_do_not_hardcode_colors():
    pattern = re.compile(r"#[0-9A-Fa-f]{6}\b")
    for path in (ROOT / "src" / "infection_review" / "desktop").glob("*.py"):
        if path.name in {"tokens.py", "theme.py"}:
            continue
        text = path.read_text(encoding="utf-8")
        assert not pattern.search(text), f"{path.name} 出现裸色值"
