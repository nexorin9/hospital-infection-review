"""T42：判定卡详情渲染结论、引用、待补项与冲突标红。"""

import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_case_detail_shows_rule_results_and_conflict(qapp):
    from infection_review.desktop.case_view import CaseDetailView

    view = CaseDetailView()
    view.set_case({
        "conclusion_draft": {"status": "待人工复核"},
        "rule_results": {
            "verdict": "待人工复核",
            "window_48h": {"verdict": "计入医院感染"},
            "site": {"infection_site": "手术切口"},
            "onset_date": "2025-03-12",
            "onset_locator": "DOC-04:病情记录",
            "mapping": {"missing": [{"evidence_key": "or.record.incision_type", "hint": "从手麻系统补"}]},
        },
        "arbitration": {"conflicts": [{"field": "判定倾向", "model": "医院感染", "resolution": "规则为准"}], "model_pending_items": ["药敏结果"]},
        "pending_items": [{"item": "感染灶部位确认", "source_system": "EMR", "owner": "经治医师"}],
        "evidence_refs": [{"ref_id": "EV-01", "source": "LIS", "record_id": "S1", "field": "organism", "excerpt": "金葡菌"}],
    })
    html = view.conclusion.toHtml()
    assert "手术切口" in html and "标红冲突" in html
    assert "感染灶部位确认" in view.pending.toHtml()
    assert "EV-01" in view.references.toHtml()
    assert "or.record.incision_type" in view.pending.toHtml()


def test_confirm_button_requires_second_confirmation(qapp, monkeypatch):
    from infection_review.desktop import widgets
    from infection_review.desktop.case_view import CaseDetailView

    calls = []
    monkeypatch.setattr(widgets, "confirm_destructive", lambda *args: calls.append(args) or False)
    view = CaseDetailView()
    view.set_case({"judge_card": {"conclusions": [{"text": "判定结论"}]}, "pending_items": []})
    assert view.confirm.isEnabled()
    view.confirm.click()
    assert len(calls) == 1 and calls[0][0] == "确认上报"
    assert "已二次确认" not in view.confirm.text()

    monkeypatch.setattr(widgets, "confirm_destructive", lambda *args: True)
    view.confirm.click()
    assert "已二次确认" in view.confirm.text()
