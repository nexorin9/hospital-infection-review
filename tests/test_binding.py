"""T6：住院流水号权威绑定、歧义拒绝、病原体归并、部位不一致。"""

from infection_review.evidence.binding import (
    bind_encounter,
    canonical_organism,
    detect_site_mismatch,
    merge_pathogens,
)


def test_same_encounter_is_bound_by_encounter_id_not_name():
    bundle = {
        "manifest": {"encounter_ref": "ENC-001", "name": "张三"},
        "lis": {"results": [{"encounter_id": "ENC-001", "organism": "金葡菌"}]},
        "emr": {"documents": [{"encounter_id": "ENC-001"}]},
        "his": {"orders": []},
        "or": {"record": {}},
    }
    result = bind_encounter(bundle)
    assert result.status == "已绑定"
    assert result.encounter_id == "ENC-001"


def test_two_encounters_same_inpatient_no_rejected():
    bundle = {
        "manifest": {"encounter_ref": "ENC-001", "inpatient_no": "00012345"},
        "lis": {"results": [
            {"encounter_id": "ENC-001", "inpatient_no": "00012345"},
            {"encounter_id": "ENC-002", "inpatient_no": "00012345"},
        ]},
    }
    result = bind_encounter(bundle)
    assert result.status == "待人工确认"
    assert "多个住院流水号" in "".join(result.reasons)


def test_pathogen_alias_and_14d_merge_keeps_originals():
    results = [
        {"organism": "金葡菌", "specimen_no": "S1", "specimen_date": "2026-01-01", "encounter_id": "E"},
        {"organism": "MRSA", "specimen_no": "S2", "specimen_date": "2026-01-10", "encounter_id": "E"},
        {"organism": "大肠杆菌", "specimen_no": "S3", "specimen_date": "2026-02-01", "encounter_id": "E"},
    ]
    events = merge_pathogens(results)
    assert canonical_organism("MRSA") == "金黄色葡萄球菌"
    assert len(events) == 2
    staph = next(item for item in events if item["canonical_organism"] == "金黄色葡萄球菌")
    ecoli = next(item for item in events if item["canonical_organism"] == "大肠埃希菌")
    assert staph["merged"] is True
    assert staph["original_names"] == ["金葡菌", "MRSA"]
    assert staph["merge_evidence"]["date_delta_days"] == 9
    assert ecoli["merged"] is False


def test_site_mismatch_is_manual_not_autocorrected():
    result = detect_site_mismatch("尿液", ["手术切口"])
    assert result["status"] == "感染灶部位待人工确认"
    assert result["auto_corrected"] is False
