"""附录 B 表式 xlsx 导出与上级平台人工提交预填稿。

导出前跑必填与枚举校验；缺项在导出件上标红并给待补项清单；
导出件不含患者可识别明文，带导出时间与规则包版本水印。
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from infection_review.cards.registry import build_registry
from infection_review.evidence.phi import redact_payload
from infection_review.rules.fields import validate_fields

RED_FILL = PatternFill("solid", fgColor="FCE8E6")
VERSION = "2026.11.1"


def export_registry(
    *,
    evidence: dict[str, Any],
    rules: dict[str, Any] | None = None,
    out_path: str | Path = "out/registry_appendix_b.xlsx",
    rule_version: str = VERSION,
) -> dict[str, Any]:
    """导出监测登记表 xlsx；返回路径与缺项清单。"""
    registry = build_registry(evidence, rules)
    validation = validate_fields(evidence | {"rules": rules or {}})
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "附录B监测登记表"
    sheet.append(["WS/T 312—2009 附录 B 表式（人工提交预填稿）"])
    sheet.append([f"导出时间：{datetime.now().astimezone().isoformat(timespec='seconds')}　规则包版本：{rule_version}"])
    sheet.append(["字段名", "填写值", "状态"])
    for field in registry["fields"]:
        value = registry["values"].get(field, "")
        missing = value in (None, "")
        sheet.append([field, value, "缺项" if missing else "已填"])
        if missing:
            for cell in sheet[sheet.max_row]:
                cell.fill = RED_FILL
                cell.font = Font(color="9C0006")
    note = workbook.create_sheet("提交说明")
    note.append(["上级监测平台无开放 API；本文件为人工提交预填稿，不得宣称已自动上报。"])
    note.append(["缺项标红，须补齐后由院感科在平台客户端人工提交。"])
    for issue in validation["issues"]:
        note.append([f"缺项：{issue['key']} —— {issue['source_hint']}"])
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(target)
    return {
        "path": str(target),
        "columns": len(registry["fields"]),
        "missing": registry["missing"],
        "validation_issues": validation["issues"],
        "watermark": {"exported_at": datetime.now().astimezone().isoformat(timespec="seconds"), "rule_version": rule_version},
    }


def export_prefill_draft(
    *,
    case_ref: str,
    fields: dict[str, Any],
    out_path: str | Path = "out/prefill_draft.json",
) -> Path:
    """上级平台人工提交用预填稿（脱敏、标注无开放 API）。"""
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "case_ref": case_ref,
        "submission_channel": "人工提交（上级平台无开放 API）",
        "fields": redact_payload(fields),
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    target.write_text(__import__("json").dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target
