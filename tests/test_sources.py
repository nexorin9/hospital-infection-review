"""T15：证据源按名去重，四路输出合并进同一证据包。"""

import pytest

from infection_review.errors import SchemaError
from infection_review.evidence.package import is_no_output
from infection_review.evidence.sources import EvidenceSource, merge_outputs, validate_sources


def test_duplicate_source_rejected():
    sources = [EvidenceSource("lis", lambda: {}), EvidenceSource("lis", lambda: {})]
    with pytest.raises(SchemaError, match="重复"):
        validate_sources(sources)


def test_four_sources_merge_into_one_package():
    sources = [
        EvidenceSource("lis", lambda: {"results": [{"specimen_no": "S1"}]}),
        EvidenceSource("emr", lambda: {"documents": [{"document_id": "D1"}]}),
        EvidenceSource("his", lambda: {"orders": [{"order_no": "O1"}]}),
        EvidenceSource("or", lambda: {"record": {"operation_no": "OP1"}}),
    ]
    package = merge_outputs(sources, manifest={"case_ref": "C1"})
    assert set(package.keys) == {"manifest", "lis", "emr", "his", "or"}
    assert not package.missing()
    assert package.get("lis")["results"][0]["specimen_no"] == "S1"


def test_failed_source_writes_no_output_not_none():
    def broken():
        raise TimeoutError("模拟超时")

    package = merge_outputs([EvidenceSource("emr", broken)])
    assert is_no_output(package.get("emr"))
    assert "emr" in package.missing()
