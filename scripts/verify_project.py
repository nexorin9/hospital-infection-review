#!/usr/bin/env python3
"""可重复验证流程：依赖 → 配置 → 运行 → 验证（全部走脱敏样例与协议替身，不连生产系统）。"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(label: str, command: list[str]) -> int:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, env=env)
    status = "OK" if completed.returncode == 0 else "FAIL"
    print(f"[{label}] {status}：{' '.join(command)}")
    if completed.returncode != 0:
        print((completed.stdout + completed.stderr)[-2000:])
    return completed.returncode


def main() -> int:
    failures = 0
    # 安装 / 依赖
    for module in ("httpx", "openpyxl", "PySide6"):
        check = subprocess.run([sys.executable, "-c", f"import {module}"], cwd=ROOT, capture_output=True)
        print(f"[依赖] {module}: {'OK' if check.returncode == 0 else 'FAIL'}")
        failures += check.returncode != 0

    # 配置：离线链路不要求真实凭据；严格模式只在有凭据时通过
    failures += _run("配置", [sys.executable, "-m", "infection_review.cli", "doctor"])

    # 运行
    failures += _run("运行", [sys.executable, "-m", "infection_review.cli", "draft", "--sample", "samples/case_001", "--out", "out/draft/CASE-001.json"])
    failures += _run("对拍", [sys.executable, "-m", "infection_review.cli", "gold"])
    failures += _run("批跑", [sys.executable, "-m", "infection_review.cli", "batch", "--cases", "samples/generated/cases.json", "--concurrency", "4"])

    # 验证产物
    draft = json.loads((ROOT / "out/draft/CASE-001.json").read_text(encoding="utf-8"))
    required = {"case_ref", "conclusion_draft", "evidence_refs", "pending_items"}
    ok = required <= set(draft) and bool(draft["evidence_refs"]) and bool(draft["pending_items"])
    print(f"[验证] 草稿四必备字段与引用/待补项：{'OK' if ok else 'FAIL'}")
    failures += not ok
    report = json.loads((ROOT / "reports/batch_run_report.json").read_text(encoding="utf-8"))
    counts = report["counts"]
    consistent = counts["success"] + counts["suspended"] + counts["failed"] == report["total_cases"]
    print(f"[验证] 批跑计数一致（{report['total_cases']} 例）：{'OK' if consistent else 'FAIL'}")
    failures += not consistent
    print(f"[结论] {'全部通过' if failures == 0 else f'{failures} 项失败'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
