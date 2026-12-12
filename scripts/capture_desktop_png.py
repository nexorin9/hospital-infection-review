#!/usr/bin/env python3
"""从真实 PySide6 工作台渲染截图（offscreen 真实控件绘制，非设计稿）。"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# offscreen 平台不会自动加载 Windows 字体目录；显式指定后中文字形才不是方框。
if os.name == "nt" and Path("C:/Windows/Fonts").is_dir():
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from PySide6.QtWidgets import QApplication  # noqa: E402

from infection_review.desktop.app import build_workbench  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUT = PROJECT_ROOT / "docs" / "screenshots"


def _save(widget, name: str) -> Path:
    target = OUT / name
    pixmap = widget.grab()
    if not pixmap.save(str(target)):
        raise SystemExit(f"截图写出失败：{target}")
    print(f"[capture] {target}（{pixmap.width()}×{pixmap.height()}，真实控件渲染）")
    return target


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    app, window = build_workbench(sample_dir=PROJECT_ROOT / "samples" / "case_001")
    window.resize(1280, 800)
    window.show()
    app.processEvents()
    _save(window, "desktop-workbench-1280.png")

    window.case.show()
    app.processEvents()
    _save(window.case, "desktop-case-detail.png")

    window.timeline.show()
    app.processEvents()
    _save(window.timeline, "desktop-timeline.png")

    window.resize(768, 760)
    app.processEvents()
    _save(window, "desktop-workbench-768.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
