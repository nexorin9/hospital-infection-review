"""T30：病例报告卡字段集。"""

from infection_review.cards.report_card import REPORT_CARD_FIELDS, build_report_card


def test_report_card_fields():
    evidence = {
        "manifest": {"case_ref": "C1", "encounter_ref": "E1", "dept": "普外科", "sex": "男", "age": 64, "admission_at": "2026-01-01 09:00"},
        "lis": {"results": [{"organism": "金葡菌", "specimen_date": "2026-01-03"}]},
        "or": {"record": {"incision_type": "Ⅱ类切口"}},
    }
    card = build_report_card(evidence, {"onset_date": "2026-01-04"})
    assert tuple(card["fields"]) == REPORT_CARD_FIELDS
    assert card["values"]["病原体"] == "金葡菌"
    assert card["values"]["感染日期"] == "2026-01-04"
    assert "药敏结果" in card["missing"]
