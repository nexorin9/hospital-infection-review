#!/usr/bin/env python3
"""把真实命令行运行回显渲染成终端截图（docs/screenshots/）。

用途：命令行产品没有界面，「实测证据」就是**终端会话本身的画面**。本脚本
**实际执行**目标命令，捕获 stdout/stderr，再把捕获到的文本逐字渲染成 PNG——
不描图、不改写、不补写任何命令没有输出的内容。

    python3 scripts/capture_terminal_png.py --python .venv/bin/python \
        --out docs/screenshots/cli-draft-session.png \
        -- -m infection_review.cli draft --sample samples/case_001 --out out/draft/CASE-001.json

依赖：Pillow（仅开发期工具，不进运行时依赖）；中英混排用 Menlo（ASCII）+ Arial Unicode（CJK）。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

BACKGROUND = (24, 26, 31)
TITLE_BAR = (38, 42, 49)
PROMPT_COLOR = (126, 231, 135)
TEXT_COLOR = (215, 218, 224)
ERROR_COLOR = (255, 161, 152)
DIM_COLOR = (139, 148, 158)

FONT_SIZE = 15
LINE_HEIGHT = 22
PADDING = 20
TITLE_HEIGHT = 30


def _find_font(candidates: list[str]) -> str | None:
    for candidate in candidates:
        if Path(candidate).is_file():
            return candidate
    return None


def _char_width(char: str) -> int:
    """终端显示宽度：东亚宽字符占 2 列。"""
    return 2 if unicodedata.east_asian_width(char) in ("W", "F") else 1


def render(text: str, command: str, out_path: Path, font_paths: tuple[str | None, str | None]) -> None:
    ascii_path, cjk_path = font_paths
    if not ascii_path:
        raise SystemExit("找不到等宽 ASCII 字体（Menlo.ttc / Monaco.ttf）")
    ascii_font = ImageFont.truetype(ascii_path, FONT_SIZE)
    cjk_font = ImageFont.truetype(cjk_path, FONT_SIZE) if cjk_path else ascii_font

    lines = text.rstrip("\n").split("\n")
    char_width = ascii_font.getlength("M")
    columns = max((sum(_char_width(char) for char in line) for line in lines), default=40)
    width = int(PADDING * 2 + char_width * max(columns, len(command) + 8)) + 12
    height = TITLE_HEIGHT + PADDING * 2 + LINE_HEIGHT * len(lines)

    image = Image.new("RGB", (width, height), BACKGROUND)
    draw = ImageDraw.Draw(image)

    # 标题栏（终端窗口样式）
    draw.rectangle([0, 0, width, TITLE_HEIGHT], fill=TITLE_BAR)
    for index, color in enumerate(((255, 95, 86), (255, 189, 46), (39, 201, 63))):
        draw.ellipse([14 + index * 18, 10, 24 + index * 18, 20], fill=color)
    draw.text((82, 7), command, font=ascii_font, fill=DIM_COLOR)

    # 正文：命令行用提示符色，stderr 用错误色，其余正文色
    y = TITLE_HEIGHT + PADDING
    for index, line in enumerate(lines):
        if index == 0:
            color = PROMPT_COLOR
        elif line.startswith("[doctor]") or line.startswith("[draft]") or line.startswith("[gold]"):
            color = PROMPT_COLOR
        elif line.startswith("[Ee]rror") or "Traceback" in line:
            color = ERROR_COLOR
        else:
            color = TEXT_COLOR
        x = PADDING
        for char in line:
            font = ascii_font if ord(char) < 0x2E80 else cjk_font
            draw.text((x, y), char, font=font, fill=color)
            x += char_width * _char_width(char)
        y += LINE_HEIGHT

    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path)
    print(f"[capture] 已写出终端截图：{out_path}（{width}×{height}，{len(lines)} 行真实回显）")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="把真实命令行回显渲染成终端截图")
    parser.add_argument("--python", default=".venv/bin/python", help="执行目标命令的解释器")
    parser.add_argument("--out", required=True, help="PNG 输出路径")
    parser.add_argument("--cwd", default=None, help="执行命令的工作目录（默认脚本所在项目根）")
    parser.add_argument("command", nargs=argparse.REMAINDER, help="要执行的命令（建议用 -- 分隔）")
    args = parser.parse_args(argv)

    command = [item for item in args.command if item != "--"]
    if not command:
        parser.error("必须给出要执行的命令")

    project_root = Path(__file__).resolve().parents[1]
    workdir = Path(args.cwd) if args.cwd else project_root
    interpreter = args.python if Path(args.python).is_absolute() else str(workdir / args.python)

    completed = subprocess.run(
        [interpreter, *command],
        cwd=workdir,
        capture_output=True,
        text=True,
    )
    captured = completed.stdout + completed.stderr
    print(captured, end="")
    print(f"[capture] 退出码：{completed.returncode}")

    display_command = " ".join(["python -m infection_review.cli", *command[2:]]) if command[:2] == ["-m", "infection_review.cli"] else " ".join(command)
    render(captured, display_command, Path(args.out), (
        _find_font(["/System/Library/Fonts/Menlo.ttc", "/System/Library/Fonts/Monaco.ttf"]),
        _find_font(["/Library/Fonts/Arial Unicode.ttf", "/System/Library/Fonts/PingFang.ttc"]),
    ))
    return completed.returncode


if __name__ == "__main__":
    raise SystemExit(main())
