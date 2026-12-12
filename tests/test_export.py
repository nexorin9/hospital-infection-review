"""T38：附录 B xlsx 导出缺项标红、人工提交预填稿与版本水印。"""

from pathlib import Path

from openpyxl import load_workbook

from infection_review.cards.export import export_prefill_draft, export_registry

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


def test_export_xlsx_marks_missing_and_watermark(tmp_path):
    evidence = {
        "manifest": {"case_ref": "C1", "admission_at": "2026-01-01 09:00"},
        "lis": {"results": [{"organism": "金葡菌", "specimen_site": "尿液", "specimen_date": "2026-01-03"}]},
        "or": {"record": {}},
    }
    outcome = export_registry(evidence=evidence, out_path=tmp_path / "registry.xlsx", rule_version="TEST-1")
    assert outcome["columns"] == 20
    assert "切口类型" in outcome["missing"]
    workbook = load_workbook(outcome["path"])
    sheet = workbook["附录B监测登记表"]
    assert "TEST-1" in str(sheet["A2"].value)
    assert "人工提交" in str(workbook["提交说明"]["A1"].value)
    red_rows = [row[0].row for row in sheet.iter_rows(min_row=4) if row[2].value == "缺项"]
    assert red_rows and all(sheet[f"A{row}"].fill.fgColor.rgb.endswith("FCE8E6") for row in red_rows)


def test_prefill_draft_is_manual_and_redacted(tmp_path):
    target = export_prefill_draft(case_ref="C1", fields={"住院号": "12345678", "病原体": "金葡菌"}, out_path=tmp_path / "prefill.json")
    text = target.read_text(encoding="utf-8")
    assert "人工提交" in text and "12345678" not in text
