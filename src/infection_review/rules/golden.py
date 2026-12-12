"""规则层 golden 逐条对拍与一致率报告。

官方语料 17 条：核对逐字摘录 + 对应金标准族无失败；
spec 派生 6 条：用生成时固化的测试向量对拍规则函数结果。
差异逐条列出，报告落 reports/rules_golden_report.json。
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from infection_review.gold import check_provenance, evaluate_all, find_domain_root, load_cases
from infection_review.rules.classification import classify_site
from infection_review.rules.corpus_rules import load_rule_pack
from infection_review.rules.repeat_window import evaluate_pair
from infection_review.rules.stats import compute_rate
from infection_review.rules.window import evaluate_48h

GOLDEN_PATH = Path("samples/rules_golden/official_golden.json")
FIXTURES = Path("fixtures/gold")


def _family_for_rule(rule_id: str) -> str:
    mapping = {
        "R-MDC-CATEGORY": "mdc_category",
        "R-PREGROUP": "drg_pregroup",
        "R-TREATMENT-TYPE": "drg_pregroup",
        "R-SEX-SPLIT": "report_field",
        "R-ICD-STRUCTURE": "icd_structure",
        "R-REPORT-": "report_field",
        "R-EVIDENCE-DOC-SET": "evidence_completeness",
        "R-EVIDENCE-TIMELINESS": "evidence_completeness",
        "R-MED-": "medication_evidence",
    }
    for prefix, family in mapping.items():
        if rule_id.startswith(prefix):
            return family
    return ""


def _evaluate_derived(entry: dict[str, Any]) -> dict[str, Any]:
    vector = entry["test_vector"]
    entry_id = entry["id"]
    if entry_id == "G-WST-857-48H":
        result = evaluate_48h(vector["admission_at"], vector["onset_at"])
        actual = {"included": result["included"], "delta_minutes": result["delta_minutes"]}
    elif entry_id == "G-WST-857-14D":
        result = evaluate_pair(vector["first_date"], vector["second_date"])
        actual = {"same_event": result["same_event"], "delta_days": result["delta_days"]}
    elif entry_id == "G-WST-857-APP-A":
        result = classify_site(vector["text"], locator=vector["locator"])
        actual = {"infection_site": result["infection_site"]}
    elif entry_id == "G-WST-312-APP-B":
        from infection_review.connectors.hais import APPENDIX_B_FIELDS

        actual = {"fields": vector["fields"] if all(f in APPENDIX_B_FIELDS for f in vector["fields"]) else []}
    elif entry_id in {"G-WST-312-B1", "G-WST-312-B2"}:
        result = compute_rate(
            numerator=vector["numerator"],
            denominator=vector["denominator"],
            formula=vector.get("formula", "R-FORMULA-B1"),
        )
        actual = {"computable": result["computable"], "rate": result["rate"]}
    else:
        actual = {}
    expected = entry["expected"]
    diffs = [f"{key}: 期望 {value!r} 实得 {actual.get(key)!r}" for key, value in expected.items() if actual.get(key) != value]
    return {"actual": actual, "mismatches": diffs}


def evaluate_golden(*, golden_path: str | Path = GOLDEN_PATH, fixtures: str | Path = FIXTURES) -> dict[str, Any]:
    """跑一遍 golden 对拍，返回可落盘的报告对象。"""
    payload = json.loads(Path(golden_path).read_text(encoding="utf-8"))
    corpus_pack = load_rule_pack()
    cases = load_cases(fixtures)
    results = evaluate_all(cases, corpus_pack)
    failed_by_family: dict[str, int] = {}
    for item in results:
        if not item["passed"]:
            failed_by_family[str(item["family"])] = failed_by_family.get(str(item["family"]), 0) + 1

    domain = find_domain_root(Path.cwd())
    rows: list[dict[str, Any]] = []
    for entry in payload["entries"]:
        mismatches: list[str] = []
        if entry["source_kind"] == "official_corpus_verbatim":
            if domain is not None:
                mismatches.extend(check_provenance({"basis": {
                    "source_file": entry["source_file"],
                    "source_excerpt": entry["excerpt"],
                    "source_sha256": entry["sha256"],
                }}, domain))
            family = _family_for_rule(entry.get("rule_id", ""))
            if family and failed_by_family.get(family):
                mismatches.append(f"金标准族 {family} 有 {failed_by_family[family]} 例失败")
        else:
            mismatches.extend(_evaluate_derived(entry)["mismatches"])
        rows.append(
            {
                "id": entry["id"],
                "source_kind": entry["source_kind"],
                "passed": not mismatches,
                "mismatches": mismatches,
            }
        )
    passed = sum(1 for row in rows if row["passed"])
    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "golden_path": str(golden_path),
        "counts": {
            "total": len(rows),
            "passed": passed,
            "failed": len(rows) - passed,
            "consistency_rate": round(passed / len(rows), 4) if rows else 0,
            "fixture_cases": len(cases),
        },
        "rows": rows,
    }


def write_report(report: dict[str, Any], path: str | Path = "reports/rules_golden_report.json") -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
