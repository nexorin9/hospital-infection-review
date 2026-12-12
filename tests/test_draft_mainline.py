"""最窄判定主干的验收测试：样例 → 判定说明草稿 JSON。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from infection_review.cli import main
from infection_review.evidence.sample_io import load_sample
from infection_review.pipeline.draft import build_draft

SAMPLE_DIR = Path(__file__).resolve().parents[1] / "samples" / "case_001"


def test_draft_contains_required_top_level_fields():
    draft = build_draft(load_sample(SAMPLE_DIR))

    for field in ("case_ref", "conclusion_draft", "evidence_refs", "pending_items"):
        assert field in draft, f"草稿缺少必备字段 {field}"
    assert draft["case_ref"]
    assert draft["conclusion_draft"]["summary"]
    assert draft["evidence_refs"], "证据引用不得为空"
    assert draft["pending_items"], "待补项不得为空（缺项必须显式暴露，不得静默填默认值）"


def test_evidence_refs_are_traceable_to_records():
    draft = build_draft(load_sample(SAMPLE_DIR))

    for ref in draft["evidence_refs"]:
        assert ref["ref_id"] and ref["source"] and ref["field"] and ref["record_id"]
        assert "<SPECIMEN_REF>" in ref["record_id"] or ref["record_id"].startswith("<")


def test_pending_items_name_source_and_owner():
    draft = build_draft(load_sample(SAMPLE_DIR))
    items = {item["item"]: item for item in draft["pending_items"]}

    assert "药敏结果" in items, "缺药敏结果时应列为待补项"
    assert "感染灶部位确认" in items, "标本部位与叙述部位不一致时应列为待补项"
    for item in items.values():
        assert item["source_system"] and item["owner"] and item["reason"]


def test_cli_writes_non_empty_draft_json(tmp_path, capsys):
    out = tmp_path / "draft.json"
    exit_code = main(["draft", "--sample", str(SAMPLE_DIR), "--out", str(out)])

    assert exit_code == 0
    assert out.is_file()
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["case_ref"] == "CASE-001"
    assert payload["conclusion_draft"]["status"] == "待人工复核"
    assert payload["evidence_refs"]
    assert payload["pending_items"]

    stdout = capsys.readouterr().out
    assert "已生成判定说明草稿" in stdout
    assert "不推进业务状态" in stdout


def test_cli_reports_missing_sample(tmp_path):
    exit_code = main(["draft", "--sample", str(tmp_path / "nope"), "--out", str(tmp_path / "x.json")])
    assert exit_code == 2


@pytest.mark.parametrize("field", ["case_ref", "conclusion_draft", "evidence_refs", "pending_items"])
def test_draft_json_is_serialisable(field):
    draft = build_draft(load_sample(SAMPLE_DIR))
    assert field in json.loads(json.dumps(draft, ensure_ascii=False))
