"""T21：组件两道闸门。"""

from infection_review.evidence.package import EvidencePackage
from infection_review.pipeline.gates import RULES_COMPONENT, can_component_run


def test_missing_or_record_blocks_rules_component():
    package = EvidencePackage.from_bundle({
        "manifest": {"case_ref": "C"},
        "lis": {"results": [{"specimen_no": "S"}]},
        "emr": {"documents": [{"document_id": "D"}]},
        "his": {"orders": []},
    })
    gate = can_component_run(RULES_COMPONENT, package, triggered=True)
    assert not gate.runnable and "or" in gate.missing


def test_trigger_gate():
    package = EvidencePackage.from_bundle({
        "manifest": {}, "lis": {"results": []}, "emr": {"documents": []},
        "his": {"orders": []}, "or": {"record": {"operation_no": "OP"}},
    })
    assert can_component_run(RULES_COMPONENT, package, triggered=False).reason == "未收到触发信号，组件不运行"
    assert can_component_run(RULES_COMPONENT, package, triggered=True).runnable
