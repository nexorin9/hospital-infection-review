"""T39：doctor 严格模式非 0、replay 续跑、export 批量导出与结构化日志。"""

import copy
import json
from pathlib import Path

from infection_review.cli import main
from infection_review.evidence.sample_io import load_sample
from infection_review.logging_setup import configure_logging, log_event
from infection_review.pipeline.runner import run_pipeline

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "case_001"


def test_doctor_strict_reports_missing_credential(monkeypatch, capsys):
    for name in ("LIS_BASE_URL", "LIS_API_TOKEN"):
        monkeypatch.delenv(name, raising=False)
    assert main(["doctor", "--strict"]) == 1
    out = capsys.readouterr().out
    assert "LIS_API_TOKEN" in out and "阻断" in out


def test_replay_cli_from_snapshot(tmp_path, capsys):
    bundle = load_sample(SAMPLE)
    incomplete = copy.deepcopy(bundle)
    incomplete["or"] = {"record": {}}
    suspended = run_pipeline(incomplete, out_dir=tmp_path)
    out = tmp_path / "replayed.json"
    exit_code = main(["replay", suspended["suspension"]["snapshot"], "--out", str(out)])
    assert exit_code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["resumed"] is True and payload["case_ref"] == "CASE-001"
    assert "已续跑" in capsys.readouterr().out


def test_export_cli(tmp_path):
    out = tmp_path / "registry.xlsx"
    exit_code = main(["export", "--sample", str(SAMPLE), "--out", str(out)])
    assert exit_code == 0 and out.is_file()
    assert (tmp_path / "prefill_draft.json").is_file()


def test_structured_log_redacts_phi(tmp_path):
    log = tmp_path / "run.jsonl"
    logger = configure_logging(log, level=20)
    logger.handlers = [handler for handler in logger.handlers if getattr(handler, "baseFilename", None) == str(log)]
    log_event(logger, "intake", case_ref="CASE-001", stage="merge", error_code="", message="患者姓名：张三丰 住院号：12345678")
    text = log.read_text(encoding="utf-8")
    assert "CASE-001" in text and "张三丰" not in text and "12345678" not in text
