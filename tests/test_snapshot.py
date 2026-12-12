"""T24 / T25：快照落盘、续跑一致性校验与损坏快照拒绝。"""

import json

import pytest

from infection_review.errors import StateError
from infection_review.evidence.snapshot import load_snapshot, save_snapshot, validate_against_graph

GRAPH = ["intake", "merge", "rules", "card"]


def _snapshot(tmp_path):
    return save_snapshot(
        case_ref="CASE-001",
        stage="suspend",
        component_visits=["intake", "merge"],
        ordered_component_names=GRAPH,
        evidence_package={"manifest": {"case_ref": "CASE-001"}},
        suspend_reason="缺手术记录",
        pending_items=[{"item": "手术记录", "owner": "手麻室"}],
        out_dir=tmp_path,
    )


def test_snapshot_roundtrip_and_graph_validation(tmp_path):
    path = _snapshot(tmp_path)
    assert path and path.name.startswith("CASE-001_suspend_")
    data = load_snapshot(path)
    validate_against_graph(data, GRAPH)
    assert data["pending_items"][0]["item"] == "手术记录"


def test_changed_graph_rejected(tmp_path):
    path = _snapshot(tmp_path)
    with pytest.raises(StateError, match="不一致"):
        validate_against_graph(load_snapshot(path), GRAPH[:-1])


def test_broken_snapshots_rejected(tmp_path):
    good = _snapshot(tmp_path)
    invalid = tmp_path / "CASE-002_suspend_20260101T000000.json"
    invalid.write_text("{not json", encoding="utf-8")
    with pytest.raises(StateError, match="JSON 非法"):
        load_snapshot(invalid)

    missing = tmp_path / "CASE-003_suspend_20260101T000000.json"
    missing.write_text(json.dumps({"case_ref": "CASE-003"}), encoding="utf-8")
    with pytest.raises(StateError, match="缺字段"):
        load_snapshot(missing)

    wrong_name = tmp_path / "bad-name.json"
    wrong_name.write_text(good.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(StateError, match="文件名"):
        load_snapshot(wrong_name)
