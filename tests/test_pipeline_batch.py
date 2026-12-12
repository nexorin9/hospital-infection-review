"""T27：200 例批跑、单例失败不中断、当日续跑不重跑已完成例。"""

from infection_review.pipeline.batch import load_generated_cases, run_batch


def test_batch_200_cases_and_single_failure(tmp_path):
    cases = load_generated_cases()[:200]
    assert len(cases) == 200
    report = run_batch(cases, concurrency=4, out_dir=tmp_path / "snap", report_path=tmp_path / "report.json")
    assert report["total_cases"] == 200
    assert report["counts"]["failed"] == 0
    assert report["counts"]["success"] + report["counts"]["suspended"] == 200
    assert report["peak_memory_bytes"] > 0 and report["elapsed_seconds"] >= 0

    # 人为注入一例坏数据：只影响该例
    broken = [dict(case) for case in cases[:5]]
    broken[2]["manifest"] = {"case_ref": "BAD", "admission_at": "not-a-date"}
    partial = run_batch(broken, concurrency=4, out_dir=tmp_path / "snap2", report_path=tmp_path / "partial.json")
    assert partial["counts"]["failed"] == 1
    assert partial["counts"]["success"] + partial["counts"]["suspended"] == 4


def test_resume_skips_completed(tmp_path):
    cases = load_generated_cases()[:6]
    first = run_batch(cases, concurrency=2, out_dir=tmp_path / "s1", report_path=tmp_path / "r1.json")
    second = run_batch(
        cases,
        concurrency=2,
        out_dir=tmp_path / "s2",
        report_path=tmp_path / "r2.json",
        previous_report=tmp_path / "r1.json",
    )
    assert first["counts"]["failed"] == 0
    assert second["counts"]["skipped"] == 6
