"""金标准对拍测试。

三层断言：

1. **规模门禁**——夹具 ≥ 50 例、负样本（应判不出 / 应拒绝 / 应报错 / 应转人工）≥ 20 例；
2. **溯源断言**——每例标注的语料文件存在、摘录在语料里**逐字**存在、sha256 一致；
3. **判定断言**——规则层对每条用例给出的结论必须等于用例的期望结论。

失败信息一律带用例编号与差异字段，便于定位到具体一条。
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from infection_review.gold import (
    check_provenance,
    load_aggregate,
    check_rule_pack_provenance,
    evaluate_all,
    find_domain_root,
    load_cases,
    load_manifest,
    normalize,
    raw_case_span,
)
from infection_review.rules.corpus_rules import load_rule_pack

PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLD_DIR = PROJECT_ROOT / "fixtures" / "gold"
RULE_PACK_PATH = PROJECT_ROOT / "rules" / "corpus_rule_pack.json"

MIN_CASES = 50
MIN_NEGATIVES = 20

DOMAIN_ROOT = find_domain_root(PROJECT_ROOT)
needs_domain = pytest.mark.skipif(
    DOMAIN_ROOT is None,
    reason="仓库未包含 domain/ 语料资产层（发布态），跳过逐字溯源核对；判定断言仍然执行",
)


@pytest.fixture(scope="module")
def cases():
    loaded = load_cases(GOLD_DIR)
    assert loaded, f"金标准夹具目录为空：{GOLD_DIR}"
    return loaded


@pytest.fixture(scope="module")
def pack():
    return load_rule_pack(RULE_PACK_PATH)


# --------------------------------------------------------------------------
# 1. 规模门禁
# --------------------------------------------------------------------------


def test_gold_set_size_meets_gate(cases):
    assert len(cases) >= MIN_CASES, f"金标准用例不足 {MIN_CASES} 例，实得 {len(cases)} 例"


def test_gold_set_has_enough_negative_samples(cases):
    negatives = [case for case in cases if case.get("negative")]
    assert len(negatives) >= MIN_NEGATIVES, (
        f"负样本不足 {MIN_NEGATIVES} 例，实得 {len(negatives)} 例"
    )
    for case in negatives:
        assert case["expect"]["verdict"] != "判定成立", (
            f"{case['case_id']} 标为负样本但期望结论是「判定成立」"
        )


def test_every_case_declares_source_and_doc_no(cases):
    for case in cases:
        basis = case.get("basis") or {}
        missing = [
            key
            for key in ("source_file", "source_doc_no", "source_anchor", "source_excerpt", "input_origin")
            if not basis.get(key)
        ]
        assert not missing, f"{case['case_id']} 的 basis 缺字段：{missing}"


def test_every_case_exposes_source_and_doc_no_at_top_level(cases):
    """来源文件与文号在顶层可直接读到（与 basis 镜像一致），不解析嵌套结构也能核对出处。"""
    for case in cases:
        basis = case.get("basis") or {}
        for key in ("source_file", "source_doc_no", "source_anchor"):
            assert case.get(key), f"{case['case_id']} 顶层缺 {key}"
            assert case[key] == basis.get(key), (
                f"{case['case_id']} 顶层 {key} 与 basis 不一致："
                f"{case[key]!r} != {basis.get(key)!r}"
            )


def test_manifest_counts_match_files(cases):
    manifest = load_manifest(PROJECT_ROOT / "fixtures" / "gold_manifest.json")
    if not manifest:
        pytest.skip("夹具清单不存在（fixtures/gold_manifest.json）")
    counts = manifest.get("counts") or {}
    assert counts.get("total") == len(cases), (
        f"清单记录 {counts.get('total')} 例，目录实际 {len(cases)} 例"
    )
    negatives = sum(1 for case in cases if case.get("negative"))
    assert counts.get("negative") == negatives, (
        f"清单记录负样本 {counts.get('negative')} 例，实际 {negatives} 例"
    )


def test_aggregate_copy_stays_in_sync(cases):
    """汇总副本必须与逐例文件一致，避免两份数据源漂移。"""
    aggregate = load_aggregate(GOLD_DIR)
    if not aggregate:
        pytest.skip("无汇总副本（fixtures/gold/00-all-cases.json）")
    assert len(aggregate) == len(cases), (
        f"汇总副本 {len(aggregate)} 例，逐例文件 {len(cases)} 例"
    )
    by_id = {case["case_id"]: case for case in cases}
    for item in aggregate:
        case_id = item["case_id"]
        assert case_id in by_id, f"汇总副本里的 {case_id} 没有对应逐例文件"
        per_case = {key: value for key, value in by_id[case_id].items() if key != "source_file_name"}
        assert item == per_case, f"{case_id} 在汇总副本与逐例文件里内容不一致"


# --------------------------------------------------------------------------
# 2. 溯源断言
# --------------------------------------------------------------------------


@needs_domain
def test_every_case_excerpt_exists_verbatim_in_corpus(cases):
    failures = []
    for case in cases:
        for problem in check_provenance(case, DOMAIN_ROOT):
            failures.append(f"{case['case_id']}: {problem}")
    assert not failures, "语料溯源失败：\n" + "\n".join(failures)


@needs_domain
def test_rule_pack_excerpts_exist_verbatim_in_corpus(pack):
    problems = check_rule_pack_provenance(pack, DOMAIN_ROOT)
    assert not problems, "规则包依据摘录与语料不一致：\n" + "\n".join(problems)


@needs_domain
def test_pack_infection_categories_match_corpus_mdc_table(pack):
    """规则包里写死的感染相关类目，必须等于语料 MDC 表中名称含「感染」的类目。"""
    table = (DOMAIN_ROOT / "groupers" / "CHS-DRG分组逻辑.md").read_text(encoding="utf-8")
    rows = re.findall(r"^\|\s*\d+\s*\|\s*(MDC[A-Z])\s*\|\s*([^|]+?)\s*\|$", table, re.M)
    assert len(rows) == 26, f"语料 MDC 表应 26 行，实得 {len(rows)} 行"
    from_corpus = {mdc for mdc, name in rows if "感染" in name}
    from_pack = set(pack.params("R-MDC-CATEGORY")["infection_related_categories"])
    assert from_pack == from_corpus, (
        f"规则包感染相关类目 {sorted(from_pack)} 与语料 MDC 表 {sorted(from_corpus)} 不一致"
    )


@needs_domain
def test_corpus_expect_quotes_match_source_file(cases):
    """用例里引用的语料结论必须与语料文件中的原文一致。"""
    for case in cases:
        quoted = case.get("corpus_expect")
        if not quoted:
            continue
        basis = case["basis"]
        path = DOMAIN_ROOT / basis["source_file"].removeprefix("domain/")
        raw = path.read_text(encoding="utf-8")
        corpus_case_id = case["case_id"].split("-", 1)[1]
        block = raw_case_span(raw, corpus_case_id)
        for key, value in quoted.items():
            if value is None:
                continue
            assert f'"{key}"' in block, f"{case['case_id']} 的语料结论缺字段 {key}"
            assert json.dumps(value, ensure_ascii=False) in block, (
                f"{case['case_id']} 引用的语料结论 {key}={value!r} 与语料文件不一致"
            )


# --------------------------------------------------------------------------
# 3. 判定断言
# --------------------------------------------------------------------------


def test_rule_layer_matches_every_gold_expectation(cases, pack):
    results = evaluate_all(cases, pack)
    failures = []
    for item in results:
        if item["passed"]:
            continue
        failures.append(
            f"{item['case_id']}（{item['family']}）：" + "；".join(item["mismatches"])
        )
    assert not failures, "金标准对拍失败：\n" + "\n".join(failures)


def test_gold_set_covers_every_rule_family(cases):
    families = {case["family"] for case in cases}
    expected = {
        "mdc_category",
        "drg_pregroup",
        "report_field",
        "icd_structure",
        "evidence_completeness",
        "medication_evidence",
    }
    assert families == expected, f"用例族不完整：缺 {sorted(expected - families)}"


def test_negative_samples_cover_rejection_paths(cases):
    """负样本必须覆盖「判不出 / 拒绝 / 报错 / 需人工复核」四种挡下方式。"""
    verdicts = {case["expect"]["verdict"] for case in cases if case.get("negative")}
    for verdict in ("判不出", "拒绝", "报错", "需人工复核"):
        assert verdict in verdicts, f"负样本未覆盖「{verdict}」路径"


def test_excerpts_are_not_placeholder_text(cases):
    """防止用「待补」「示例」之类占位冒充语料摘录。"""
    for case in cases:
        excerpt = normalize(case["basis"]["source_excerpt"])
        assert len(excerpt) >= 6, f"{case['case_id']} 的摘录过短：{case['basis']['source_excerpt']!r}"
        assert "待补" not in excerpt and "TODO" not in excerpt, (
            f"{case['case_id']} 的摘录含占位文本"
        )
