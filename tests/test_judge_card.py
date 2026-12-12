"""T29：判定说明卡结论带引用；无引用结论不进卡。"""

import pytest

from infection_review.cards.judge_card import build_judge_card
from infection_review.errors import SchemaError

DRAFT = {
    "case_ref": "C-1",
    "evidence_refs": [
        {"ref_id": "EV-1", "source": "LIS", "record_id": "S1", "field": "organism", "excerpt": "金葡菌"},
        {"ref_id": "EV-2", "source": "EMR", "record_id": "D1", "field": "body_text", "excerpt": "切口红肿"},
    ],
    "conclusion_draft": {"basis": ["依据"], "exclusions": ["排除"], "disclaimer": "草稿"},
}
RULES = {"window_48h": {"verdict": "计入医院感染"}, "site": {"infection_site": "手术切口"}}


def test_card_contains_basis_exclusions_and_refs():
    card = build_judge_card(case_ref="C-1", draft=DRAFT, rule_results=RULES)
    assert card["principle"] and card["judgment_basis"] == ["依据"]
    assert card["exclusion_basis"] == ["排除"]
    assert all(conclusion["refs"] for conclusion in card["conclusions"])


def test_card_rejects_no_refs():
    with pytest.raises(SchemaError, match="引用"):
        build_judge_card(case_ref="C-2", draft={"case_ref": "C-2", "evidence_refs": [], "conclusion_draft": {}})
