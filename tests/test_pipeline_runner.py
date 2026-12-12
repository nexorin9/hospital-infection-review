"""T26：单例主路径闭环与快照续跑结论一致。"""

import copy
from pathlib import Path

from infection_review.evidence.sample_io import load_sample
from infection_review.pipeline.runner import resume_from_snapshot, run_pipeline

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


def test_runner_end_to_end(tmp_path):
    result = run_pipeline(load_sample(SAMPLE), out_dir=tmp_path)
    assert result["case_ref"] == "CASE-001"
    assert result["conclusion_draft"]["rule_verdict"].startswith("待人工复核")
    assert result["judge_card"]["conclusions"]
    assert result["rule_results"]["window_48h"]["included"] is True
    assert result["rule_results"]["site"]["infection_site"] == "手术切口"
    assert result["arbitration"]["rule_priority"] == "规则为准"
    assert result["component_visits"][-2:] == ["rules", "card"]


def test_suspend_then_resume_matches_full_run(tmp_path):
    bundle = load_sample(SAMPLE)
    incomplete = copy.deepcopy(bundle)
    incomplete["or"] = {"record": {}}
    suspended = run_pipeline(incomplete, out_dir=tmp_path)
    assert suspended["status"] == "缺料挂起"
    assert suspended["suspension"]["snapshot"]
    resumed = resume_from_snapshot(suspended["suspension"]["snapshot"], updated_bundle=bundle)
    full = run_pipeline(bundle, out_dir=tmp_path)
    assert resumed["resumed"] is True
    assert resumed["conclusion_draft"]["status"] == full["conclusion_draft"]["status"]
    assert resumed["rule_results"]["site"]["infection_site"] == full["rule_results"]["site"]["infection_site"]
