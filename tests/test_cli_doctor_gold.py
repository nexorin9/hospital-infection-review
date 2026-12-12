"""``gold`` 对拍与 ``doctor`` 自检两个子命令的验收测试。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from infection_review.cli import main

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = PROJECT_ROOT / "fixtures" / "gold"
RULE_PACK = PROJECT_ROOT / "rules" / "corpus_rule_pack.json"


def test_gold_reports_all_cases_pass(tmp_path, capsys):
    report_path = tmp_path / "gold_report.json"
    exit_code = main(
        [
            "gold",
            "--fixtures",
            str(GOLD_DIR),
            "--rule-pack",
            str(RULE_PACK),
            "--out",
            str(report_path),
        ]
    )
    stdout = capsys.readouterr().out

    assert exit_code == 0, stdout
    assert "对拍失败 0 例" in stdout
    assert "用例 63 例" in stdout

    payload = json.loads(report_path.read_text(encoding="utf-8"))
    assert payload["counts"]["total"] >= 50
    assert payload["counts"]["negative"] >= 20
    assert payload["counts"]["failed"] == 0
    assert payload["provenance_problems"] == []
    assert payload["rule_pack"]["pack_version"]


def test_gold_reports_missing_fixtures(tmp_path, capsys):
    exit_code = main(
        [
            "gold",
            "--fixtures",
            str(tmp_path / "nope"),
            "--rule-pack",
            str(RULE_PACK),
        ]
    )
    stderr = capsys.readouterr().err
    assert exit_code == 2
    assert "夹具读取失败" in stderr


def test_gold_detects_a_tampered_fixture(tmp_path, capsys, monkeypatch):
    """把一条用例的期望结论改掉，对拍必须报失败 —— 证明对拍不是恒真。"""
    tampered_dir = tmp_path / "gold"
    tampered_dir.mkdir()
    source = json.loads((GOLD_DIR / "f3-qc-001.json").read_text(encoding="utf-8"))
    source["expect"]["verdict"] = "判定成立"
    (tampered_dir / "f3-qc-001.json").write_text(
        json.dumps(source, ensure_ascii=False), encoding="utf-8"
    )

    exit_code = main(
        [
            "gold",
            "--fixtures",
            str(tampered_dir),
            "--rule-pack",
            str(RULE_PACK),
        ]
    )
    stdout = capsys.readouterr().out
    assert exit_code == 1
    assert "对拍失败 f3-qc-001" in stdout


def test_doctor_reports_ok_state(capsys, monkeypatch):
    monkeypatch.chdir(PROJECT_ROOT)
    exit_code = main(["doctor"])
    stdout = capsys.readouterr().out

    assert exit_code == 0, stdout
    assert "[doctor] ① 依赖" in stdout
    assert "[doctor] ② 配置" in stdout
    assert "[doctor] ③ 语料与夹具" in stdout
    assert "金标准夹具" in stdout


def test_doctor_flags_missing_fixture_dir(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    exit_code = main(["doctor"])
    stdout = capsys.readouterr().out

    assert exit_code == 1
    assert "[缺失]" in stdout
    assert "修复：" in stdout, "自检必须给出可执行的修复提示"


def test_doctor_never_prints_credential_values(capsys, monkeypatch):
    monkeypatch.setenv("LIS_API_TOKEN", "SECRET-TOKEN-VALUE")
    monkeypatch.chdir(PROJECT_ROOT)
    exit_code = main(["doctor"])
    stdout = capsys.readouterr().out

    assert exit_code == 0
    assert "SECRET-TOKEN-VALUE" not in stdout, "自检输出不得回显凭据取值"
