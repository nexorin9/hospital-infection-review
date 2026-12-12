"""T34：三段提示、首现日期回指原文、无引用日期被结构校验拒绝。"""

import pytest

from infection_review.errors import SchemaError
from infection_review.model.prompts import TEMPLATES, prompt_hash, render
from infection_review.model.schemas import validate_model_output


def test_three_stage_prompts_and_hash():
    assert set(TEMPLATES) == {"extract", "attribute", "card"}
    assert prompt_hash("extract") != prompt_hash("card")
    rendered = render("extract", evidence_text="术后第3天切口红肿渗液")
    assert "paragraph_locator" in rendered and "术后第3天切口红肿渗液" in rendered
    assert "不输出诊断或治疗建议" in render("attribute", extracted="{}")


def test_onset_date_without_reference_rejected():
    payload = {
        "infection_site": "手术切口",
        "onset_date": "2026-01-04",
        "onset_evidence_ref": "",
        "tendency": "待人工判定",
        "pending_items": [],
        "evidence_refs": [{"ref_id": "EV-1", "source": "EMR", "excerpt": "切口红肿"}],
    }
    with pytest.raises(SchemaError, match="原文段落引用"):
        validate_model_output(payload)
