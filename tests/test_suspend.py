"""T23：缺料挂起点名责任人，期间业务状态不推进。"""

from infection_review.evidence.package import EvidencePackage
from infection_review.pipeline.suspend import build_pending, suspend_case


def test_pending_items_name_system_owner_and_key():
    package = EvidencePackage.from_bundle({"manifest": {"case_ref": "C"}})
    pending = build_pending(package)
    assert {item["evidence_key"] for item in pending} == {"lis", "emr", "his", "or"}
    assert all(item["source_system"] and item["owner"] and item["blocking"] for item in pending)


def test_suspend_writes_snapshot_and_no_state_advance(tmp_path):
    package = EvidencePackage.from_bundle({"manifest": {"case_ref": "C"}})
    result = suspend_case(
        case_ref="C",
        package=package,
        component_visits=["intake", "merge", "gates"],
        ordered_component_names=["intake", "merge", "gates", "rules", "card"],
        reason="必填槽缺失：or",
        pending_items=build_pending(package),
        out_dir=tmp_path,
    )
    assert result["status"] == "缺料挂起" and result["state_advanced"] is False
    assert result["snapshot"] and "C_suspend_" in result["snapshot"]
