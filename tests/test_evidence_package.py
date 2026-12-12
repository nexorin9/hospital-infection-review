"""T4：证据包 schema 与显式无输出标记。"""

import pytest

from infection_review.evidence.package import (
    EvidencePackage,
    decode,
    encode,
    is_no_output,
    no_output,
)
from infection_review.errors import SchemaError


def test_fixed_keys_and_get_set_has():
    package = EvidencePackage({"manifest": {"case_ref": "CASE-001"}, "lis": {"results": []}})
    assert package.has("manifest") and package.has("lis")
    assert not package.has("emr")
    assert package.get("lis") == {"results": []}
    with pytest.raises(SchemaError):
        package.set("unknown", {})
    with pytest.raises(SchemaError):
        package.get("unknown")


def test_none_rejected_but_no_output_accepted():
    package = EvidencePackage()
    with pytest.raises(SchemaError, match="None"):
        package.set("emr", None)
    package.set("emr", no_output("EMR", "上游超时").as_dict())
    assert "emr" in package.missing()
    assert is_no_output(package.get("emr"))
    assert decode(encode(package.get("emr"))).source == "EMR"


def test_from_bundle_marks_missing_sources():
    package = EvidencePackage.from_bundle({"manifest": {"case_ref": "C"}})
    assert package.has("manifest")
    assert set(package.missing()) == {"lis", "emr", "his", "or"}
    assert all(is_no_output(package.get(name)) for name in package.missing())
