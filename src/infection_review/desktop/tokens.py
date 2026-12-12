"""桌面设计 token（令牌先行，源码不出现裸色值/裸字号）。

取用参考：../uis/UI_BASELINE.md §2–4 / §8（医院信息系统视觉基线，硬约束）；
ant-design/DESIGN.md 的三层令牌结构；qdarkstyle 的 QSS 变量化写法（MIT）。
pyqt-fluent-widgets 为 GPL-3.0，只参考结构/视觉，不复制代码。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

# 浅色：低饱和中性蓝灰底 + 单一强调色
LIGHT: dict[str, Any] = {
    "page_bg": "#F7F8F8",
    "panel_bg": "#FFFFFF",
    "border": "#E3E7EA",
    "text": "#1A1F24",
    "text_secondary": "#5B6670",
    "text_placeholder": "#98A2AC",
    "accent": "#175CD3",
    "accent_hover": "#1250BA",
    "accent_pressed": "#0E439E",
    "ring": "#175CD3",
    "danger": "#B42318",
    "warning": "#B54708",
    "success": "#067647",
    "info": "#175CD3",
    "danger_bg": "#FCE8E6",
    "warning_bg": "#FFFAEB",
    "success_bg": "#ECFDF3",
    "info_bg": "#EFF8FF",
    "row_hover": "#F2F5F7",
    "row_selected": "#DCE9FA",
    "shadow": "#1A1F2414",
    "space_1": "4px",
    "space_2": "8px",
    "space_3": "12px",
    "space_4": "16px",
    "space_5": "20px",
    "space_6": "24px",
    "radius": "6px",
    "radius_small": "4px",
    "text_2xs": "11px",
    "text_xs": "12px",
    "text_sm": "13px",
    "text_base": "14px",
    "text_lg": "16px",
    "text_xl": "20px",
    "text_2xl": "26px",
    "row_height": "36px",
    "header_height": "40px",
    "button_height": "32px",
    "dur_1": "120ms",
    "dur_2": "180ms",
    "dur_3": "240ms",
}

# 深色：独立令牌，不做反相（UI_BASELINE §4）
DARK: dict[str, Any] = deepcopy(LIGHT) | {
    "page_bg": "#111820",
    "panel_bg": "#18222C",
    "border": "#2C3A47",
    "text": "#E6EDF3",
    "text_secondary": "#9AA8B5",
    "text_placeholder": "#667787",
    "accent": "#5B9BFF",
    "accent_hover": "#7AAEFF",
    "accent_pressed": "#4B88E0",
    "ring": "#7AAEFF",
    "danger": "#F97066",
    "warning": "#FDB022",
    "success": "#32D583",
    "info": "#79C0FF",
    "danger_bg": "#3A1D1C",
    "warning_bg": "#3A2A12",
    "success_bg": "#12332A",
    "info_bg": "#122C42",
    "row_hover": "#1F2B37",
    "row_selected": "#254263",
    "shadow": "#00000055",
}

THEMES = {"light": LIGHT, "dark": DARK}

#: 语义色映射：状态必须同时有文字/图形，不只靠颜色（WCAG 1.4.1）
SEMANTIC_STATUS = {
    "候选": "info",
    "取证中": "info",
    "缺料挂起": "warning",
    "待人工复核": "warning",
    "已上报": "success",
    "已回写": "success",
    "上报失败待重试": "danger",
    "待人工判定": "danger",
}


def tokens(theme: str = "light") -> dict[str, Any]:
    if theme not in THEMES:
        raise KeyError(f"未知主题：{theme}")
    return deepcopy(THEMES[theme])
