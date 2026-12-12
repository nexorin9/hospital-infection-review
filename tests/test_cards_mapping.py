"""T28 / T31：逐字段映射、缺失定位与规则-模型冲突标红。"""

from pathlib import Path

from infection_review.cards.arbitration import arbitrate
from infection_review.cards.mapping import map_fields
from infection_review.evidence.sample_io import load_sample

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


def test_mapping_missing_key_located():
    bundle = load_sample(SAMPLE)
    bundle["or"] = {"record": {}}
    evidence = bundle | {"rules": {"infection_site": "手术切口", "onset_date": "2025-03-12"}}
    result = map_fields(evidence)
    assert result["count"] >= 8
    missing_keys = [row["evidence_key"] for row in result["missing"]]
    assert "or.record.incision_type" in missing_keys
    assert all(row["hint"] for row in result["missing"])


def test_conflict_marked_red_and_rule_wins():
    rule = {"verdict": "非医院感染（48 h 窗内）", "tendency": "非医院感染"}
    model = {"status": "模型草稿", "payload": {"tendency": "医院感染", "pending_items": ["药敏结果"]}}
    result = arbitrate(rule, model)
    assert result["final"] == rule["verdict"]
    assert result["conflicts"][0]["severity"] == "red"
    assert result["model_pending_items"] == ["药敏结果"]
