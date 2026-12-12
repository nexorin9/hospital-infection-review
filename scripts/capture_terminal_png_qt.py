#!/usr/bin/env python3
"""执行真实命令并用 Qt 逐字渲染终端回显为 PNG（不描图、不改写输出）。

    python scripts/capture_terminal_png_qt.py --out docs/screenshots/cli-export-session.png \
        -- python -m infection_review.cli export --sample samples/case_001 --out out/registry_appendix_b.xlsx

只依赖 PySide6（产品已有依赖），不依赖 Pillow。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import QApplication

BACKGROUND = QColor("#1A1F24")
BAR = QColor("#2C3A47")
PROMPT = QColor("#7EE787")
TEXT = QColor("#D7DAE0")
ERROR = QColor("#FFA198")
DIM = QColor("#8B949E")


def render(text: str, command: str, out_path: Path, font_size: int = 14) -> None:
    if QApplication.instance() is None:
        QApplication([])
    font = QFont("Consolas")
    font.setPointSize(font_size)
    lines = text.rstrip("\n").split("\n")
    # 中英混排按 2 列宽估算，保证长中文行不被裁切
    width = max(640, min(1800, int(max(len(line) for line in lines) * font_size * 1.15) + 40))
    line_height = int(font_size * 1.65)
    height = 34 + 24 + line_height * len(lines)
    image = QImage(width, height, QImage.Format.Format_RGB32)
    image.fill(BACKGROUND)
    painter = QPainter(image)
    painter.setFont(font)
    painter.fillRect(0, 0, width, 34, BAR)
    painter.setPen(PROMPT)
    painter.drawText(12, 23, f"$ {command}")
    y = 34 + 20
    for index, line in enumerate(lines):
        if index == 0 or line.startswith(("[draft]", "[gold]", "[doctor]", "[batch]", "[export]", "[replay]")):
            painter.setPen(PROMPT)
        elif "Traceback" in line or "失败" in line or "Error" in line:
            painter.setPen(ERROR)
        else:
            painter.setPen(TEXT)
        painter.drawText(14, y, line[:240])
        y += line_height
    painter.end()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if not image.save(str(out_path)):
        raise SystemExit(f"PNG 写出失败：{out_path}")
    print(f"[capture] {out_path}（{width}×{height}，{len(lines)} 行真实回显）")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="实跑命令并渲染终端截图")
    parser.add_argument("--out", required=True)
    parser.add_argument("--font-size", type=int, default=14)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    command = [item for item in args.command if item != "--"]
    if not command:
        parser.error("必须给出命令")
    project_root = Path(__file__).resolve().parents[1]
    completed = subprocess.run(command, cwd=project_root, capture_output=True, text=True)
    print(completed.stdout, end="")
    print(completed.stderr, end="", file=sys.stderr)
    render(
        completed.stdout + completed.stderr,
        " ".join(command),
        project_root / args.out,
        font_size=args.font_size,
    )
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
