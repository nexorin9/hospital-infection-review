"""日频批量编排：200+ 例跑批、并发上限、单例失败不中断、当日可续跑。"""

from __future__ import annotations

import json
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from infection_review.errors import AppError
from infection_review.pipeline.runner import run_pipeline


def load_generated_cases(path: str | Path = "samples/generated/cases.json") -> list[dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return list(payload.get("cases") or [])


def _one(case: dict[str, Any], out_dir: str) -> dict[str, Any]:
    case_ref = str((case.get("manifest") or {}).get("case_ref") or "<CASE_REF>")
    try:
        result = run_pipeline(case, out_dir=out_dir)
        status = result.get("status") or result.get("conclusion_draft", {}).get("status", "待人工复核")
        return {"case_ref": case_ref, "ok": True, "status": status, "error_code": ""}
    except AppError as exc:
        return {"case_ref": case_ref, "ok": False, "status": "失败", "error_code": exc.code, "message": str(exc)}
    except Exception as exc:  # 单例故障不影响整批
        return {"case_ref": case_ref, "ok": False, "status": "失败", "error_code": "SCHEMA_INVALID", "message": str(exc)}


def run_batch(
    cases: Iterable[dict[str, Any]],
    *,
    concurrency: int = 4,
    out_dir: str = "out/snapshots/batch",
    report_path: str | Path = "reports/batch_run_report.json",
    previous_report: str | Path | None = None,
) -> dict[str, Any]:
    """按并发上限跑批；已完成例（case_ref + 阶段）当日不重复跑。"""
    cases = list(cases)
    completed: dict[str, str] = {}
    if previous_report and Path(previous_report).is_file():
        old = json.loads(Path(previous_report).read_text(encoding="utf-8"))
        completed = {
            item["case_ref"]: item.get("status", "")
            for item in old.get("results", [])
            if item.get("ok")
        }
    pending = [case for case in cases if str((case.get("manifest") or {}).get("case_ref")) not in completed]
    started = time.perf_counter()
    tracemalloc.start()
    results: list[dict[str, Any]] = [
        {"case_ref": ref, "ok": True, "status": status, "error_code": "", "skipped": True}
        for ref, status in completed.items()
    ]
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        futures = {pool.submit(_one, case, out_dir): case for case in pending}
        for future in as_completed(futures):
            results.append(future.result())
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    counts = {
        "success": sum(1 for item in results if item["ok"] and item.get("status") != "缺料挂起"),
        "suspended": sum(1 for item in results if item["ok"] and item.get("status") == "缺料挂起"),
        "failed": sum(1 for item in results if not item["ok"]),
        "skipped": sum(1 for item in results if item.get("skipped")),
    }
    report = {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total_cases": len(cases),
        "concurrency": concurrency,
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "peak_memory_bytes": peak,
        "success_rate": round(counts["success"] / len(cases), 4) if cases else 0,
        "counts": counts,
        "failed_cases": [item for item in results if not item["ok"]],
        "results": results,
    }
    target = Path(report_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report
