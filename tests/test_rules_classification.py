"""T19：附录 A 部位分类映射，无引用不进报告卡。"""

from infection_review.rules.classification import allowed_sites, classify_site


def test_classify_site_uses_rule_pack_enum():
    result = classify_site("术后第4天切口红肿伴渗液", locator="DOC-04:病情记录")
    assert result["infection_site"] in allowed_sites()
    assert result["infection_site"] == "手术切口"
    assert result["evidence_ref"] == "DOC-04:病情记录"


def test_multiple_hits_records_secondary():
    result = classify_site("切口红肿，咳嗽咳痰", locator="DOC-05")
    assert result["infection_site"] and result["secondary"]


def test_no_locator_requires_manual():
    assert classify_site("无明确部位")["verdict"] == "需人工复核"
