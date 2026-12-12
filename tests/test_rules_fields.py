"""T20：必填字段与枚举校验，失败定位到证据包键。"""

from infection_review.rules.fields import validate_fields


def test_missing_field_located():
    data = {"manifest": {}, "lis": {"results": []}}
    result = validate_fields(data)
    assert not result["valid"]
    keys = [issue["key"] for issue in result["issues"]]
    assert "manifest.case_ref" in keys and "lis.results[0].organism" in keys
    assert all(issue["source_hint"] for issue in result["issues"])


def test_valid_data_and_enum_check():
    data = {
        "manifest": {"case_ref": "C1"},
        "lis": {"results": [{"organism": "金葡菌", "specimen_date": "2026-01-01"}]},
        "rules": {"infection_site": "手术切口"},
        "疾病转归": "不存在枚举",
    }
    result = validate_fields(data)
    assert any(issue["key"] == "疾病转归" for issue in result["issues"])
