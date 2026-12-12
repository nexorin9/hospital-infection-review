"""T18：14 d 重复感染窗（13 天 / 14 天整 / 15 天）与合并证据。"""

from infection_review.rules.repeat_window import evaluate_pair, merge_events


def test_boundaries_and_evidence():
    d13 = evaluate_pair("2026-01-01", "2026-01-14", first_site="手术切口", second_site="手术切口")
    d14 = evaluate_pair("2026-01-01", "2026-01-15", first_site="手术切口", second_site="手术切口")
    d15 = evaluate_pair("2026-01-01", "2026-01-16", first_site="手术切口", second_site="手术切口")
    assert d13["same_event"] and d14["same_event"] and not d15["same_event"]
    assert d14["delta_days"] == 14 and d14["merge_evidence"]["inclusive"] is True


def test_site_mismatch_never_merges():
    result = evaluate_pair("2026-01-01", "2026-01-05", first_site="手术切口", second_site="泌尿道")
    assert not result["same_event"]
    assert result["status"] == "感染灶部位待人工确认"


def test_merge_events_keeps_originals():
    events = [
        {"case_ref": "A", "infection_site": "手术切口", "onset_date": "2026-01-01"},
        {"case_ref": "B", "infection_site": "手术切口", "onset_date": "2026-01-10"},
        {"case_ref": "C", "infection_site": "手术切口", "onset_date": "2026-02-01"},
    ]
    merged = merge_events(events)
    assert len(merged) == 2
    assert merged[0]["merged_refs"] == ["A", "B"]
    assert merged[0]["merge_evidence"][0]["delta_days"] == 9
