"""T20：23 条 golden 逐条对拍，一致率 100% 且落报告。"""

from infection_review.rules.golden import evaluate_golden, write_report


def test_golden_all_pass_and_report(tmp_path):
    report = evaluate_golden()
    assert report["counts"]["total"] >= 20
    assert report["counts"]["consistency_rate"] == 1.0
    assert all(row["passed"] for row in report["rows"])
    target = write_report(report, tmp_path / "rules_golden_report.json")
    assert target.is_file()
