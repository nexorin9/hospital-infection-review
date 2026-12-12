"""命令行入口：运维排障通道 + 单例/批量判定主路径。

子命令：draft / gold / doctor / replay / export / batch / ui。
产品主路径是「阳性结果 → 证据包 → 闸门 → 规则 → 判定草稿」，CLI 只负责入口与回显，
不另起并行实现。replay / batch 与 draft 共用 pipeline/runner 同一条判定路径。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from infection_review.evidence.sample_io import SampleNotFoundError, load_sample
from infection_review.gold import (
    check_provenance,
    check_rule_pack_provenance,
    evaluate_all,
    find_domain_root,
    load_cases,
    summarize,
)
from infection_review.errors import ALL_ERROR_CODES
from infection_review.pipeline.batch import load_generated_cases, run_batch
from infection_review.pipeline.runner import resume_from_snapshot, run_pipeline
from infection_review.rules.corpus_rules import RulePackError, load_rule_pack
from infection_review.yaml_compat import HAS_PYYAML

DEFAULT_SAMPLE = "samples/case_001"
DEFAULT_OUT_DIR = "reports/draft"
DEFAULT_GOLD_DIR = "fixtures/gold"
DEFAULT_RULE_PACK = "rules/corpus_rule_pack.json"

#: 院内真实接口的凭据位（只检查是否设置，不打印取值）
CREDENTIAL_VARS = [
    "LIS_BASE_URL", "LIS_API_TOKEN", "EMR_BASE_URL", "EMR_API_TOKEN",
    "HIS_BASE_URL", "HIS_API_TOKEN", "OR_BASE_URL", "OR_API_TOKEN",
    "HAIS_BASE_URL", "HAIS_API_TOKEN",
]

#: 运行时依赖；缺任一项都跑不了真实取数 / 导出链路
RUNTIME_MODULES = [
    ("httpx", "出站 HTTP/JSON 客户端"),
    ("openpyxl", "附录 B 表式 xlsx 导出"),
]


def _write_json(path: str | Path, payload: Any) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def _cmd_draft(args: argparse.Namespace) -> int:
    """由样例生成判定说明草稿 JSON（走完整单例主路径）。"""
    try:
        bundle = load_sample(args.sample)
    except SampleNotFoundError as exc:
        print(f"[draft] 样例读取失败：{exc}", file=sys.stderr)
        return 2

    draft = run_pipeline(bundle, out_dir=args.snapshot_dir)
    out_path = Path(args.out) if args.out else Path(DEFAULT_OUT_DIR) / f"{draft['case_ref']}.json"
    _write_json(out_path, draft)

    if args.stdout:
        print(json.dumps(draft, ensure_ascii=False, indent=2))
    print(f"[draft] 已生成判定说明草稿：{out_path}")
    print(f"[draft] 病例号：{draft['case_ref']}　状态：{draft['conclusion_draft']['status']}")
    print(f"[draft] 证据引用：{len(draft['evidence_refs'])} 条　待补项：{len(draft['pending_items'])} 项")
    for index, item in enumerate(draft["pending_items"], start=1):
        print(f"         {index}. {item['item']}（{item['source_system']} —— 找{item['owner']}补）")
    if draft.get("rule_results"):
        rules = draft["rule_results"]
        print(
            f"[draft] 规则层：48h={rules['window_48h'].get('verdict', '未判定')}　"
            f"部位={rules['site']['infection_site']}　14d={rules['repeat_14d'].get('status', '单例不合并')}"
        )
    if draft.get("suspension"):
        print(f"[draft] 缺料挂起，快照：{draft['suspension']['snapshot']}")
    print("[draft] 说明：草稿不推进业务状态、不上报、不回写，须由院感科人工复核。")
    return 0


def _cmd_gold(args: argparse.Namespace) -> int:
    """金标准对拍：规则层结论 vs 语料用例期望。"""
    try:
        pack = load_rule_pack(args.rule_pack)
    except RulePackError as exc:
        print(f"[gold] 规则包读取失败：{exc}", file=sys.stderr)
        return 2
    try:
        cases = load_cases(args.fixtures)
    except Exception as exc:
        print(f"[gold] 夹具读取失败：{exc}", file=sys.stderr)
        return 2
    if not cases:
        print(f"[gold] 夹具目录为空：{args.fixtures}", file=sys.stderr)
        return 2

    results = evaluate_all(cases, pack)
    report = summarize(results)
    domain_root = find_domain_root(Path.cwd())
    provenance: list[str] = []
    if domain_root is not None:
        provenance = check_rule_pack_provenance(pack, domain_root)
        for case in cases:
            provenance.extend(check_provenance(case, domain_root))

    by_family: dict[str, dict[str, int]] = {}
    for item in results:
        bucket = by_family.setdefault(item["family"], {"total": 0, "negative": 0, "failed": 0})
        bucket["total"] += 1
        if item["negative"]:
            bucket["negative"] += 1
        if not item["passed"]:
            bucket["failed"] += 1

    payload = {
        "rule_pack": {"pack_id": pack.pack_id, "pack_version": pack.pack_version},
        "fixtures_dir": str(args.fixtures),
        "domain_root": str(domain_root) if domain_root else None,
        "counts": {
            "total": report["total"], "negative": report["negative"],
            "positive": report["positive"], "failed": report["failed"], "by_family": by_family,
        },
        "failed_cases": [
            {"case_id": item["case_id"], "family": item["family"], "mismatches": item["mismatches"]}
            for item in report["failed_cases"]
        ],
        "provenance_problems": provenance,
        "known_gaps": list(pack.known_gaps),
        "results": [
            {
                "case_id": item["case_id"], "family": item["family"], "negative": item["negative"],
                "expected": item["expected"], "actual": item["actual"], "check": item["check"],
                "passed": item["passed"],
            }
            for item in results
        ],
    }
    if args.out:
        _write_json(args.out, payload)
    print(f"[gold] 规则包：{pack.pack_id} v{pack.pack_version}")
    print(f"[gold] 夹具目录：{args.fixtures}　用例 {report['total']} 例（负样本 {report['negative']}，正样本 {report['positive']}）")
    print(f"[gold] 语料根：{domain_root if domain_root else '未找到（发布态无 domain/，跳过逐字溯源核对）'}")
    for family, bucket in sorted(by_family.items()):
        print(f"       {family}: {bucket['total']} 例（负样本 {bucket['negative']}，对拍失败 {bucket['failed']}）")
    if provenance:
        print(f"[gold] 语料溯源问题 {len(provenance)} 条：")
        for problem in provenance[:20]:
            print(f"       - {problem}")
    else:
        print("[gold] 语料溯源：全部摘录在语料文件中逐字命中")
    for item in report["failed_cases"]:
        print(f"[gold] 对拍失败 {item['case_id']}（{item['family']}）：" + "；".join(item["mismatches"]))
    if args.out:
        print(f"[gold] 对拍报告：{args.out}")
    print(
        f"[gold] 结论：{'全部通过' if report['failed'] == 0 and not provenance else '存在失败项'}"
        f"（对拍失败 {report['failed']} 例，溯源问题 {len(provenance)} 条）"
    )
    return 0 if (report["failed"] == 0 and not provenance) else 1


def _cmd_doctor(args: argparse.Namespace) -> int:
    """自检：依赖 / 配置 / 语料 / 规则包 / 固定错误码。"""
    blocking = 0
    print("[doctor] 医院感染病例判定上报系统 —— 环境自检")
    print(f"[doctor] 工作目录：{Path.cwd()}")
    print("[doctor] ① 依赖")
    for module_name, purpose in RUNTIME_MODULES:
        try:
            __import__(module_name)
            print(f"       [OK] {module_name}（{purpose}）")
        except ImportError:
            blocking += 1
            print(f"       [缺失] {module_name}（{purpose}）")
            print("              修复：pip install -r requirements.txt")
    print(f"       [{'OK' if HAS_PYYAML else '回退'}] PyYAML（缺失时使用内置规则包 YAML 子集解析器）")

    print("[doctor] ② 配置（凭据只从环境变量读；缺项不静默降级）")
    missing_env = [name for name in CREDENTIAL_VARS if not os.environ.get(name)]
    if missing_env:
        print(f"       [提示] 未设置 {len(missing_env)} 个院内接口凭据位：{', '.join(missing_env)}")
        print("              离线链路（draft / gold / batch）不需要凭据；跑真实取数前须导出为环境变量")
        if args.strict:
            blocking += len(missing_env)
            print("       [阻断] --strict 模式要求六个端点凭据齐备，缺项逐条见上")
    else:
        print("       [OK] 院内接口凭据位均已设置")
    model_missing = [name for name in ("MODEL_BASE_URL", "MODEL_API_KEY", "MODEL") if not os.environ.get(name)]
    if model_missing:
        print(f"       [提示] 模型端点未设置：{', '.join(model_missing)}（不可达时置「待人工判定」）")
    else:
        print("       [OK] 模型端点配置已设置")

    print("[doctor] ③ 语料与夹具")
    sample_dir = Path(args.sample)
    if sample_dir.is_dir():
        print(f"       [OK] 样例目录：{sample_dir}")
    else:
        blocking += 1
        print(f"       [缺失] 样例目录不存在：{sample_dir}")
        print("              修复：确认已切换到项目根目录 hospital-infection-review/ 再运行")
    try:
        cases = load_cases(Path(args.gold_dir))
    except Exception as exc:
        cases = []
        blocking += 1
        print(f"       [缺失] 金标准夹具不可用：{exc}")
    if cases:
        negatives = sum(1 for case in cases if case.get("negative"))
        print(f"       [OK] 金标准夹具：{args.gold_dir}（{len(cases)} 例，负样本 {negatives}）")
        if len(cases) < 50 or negatives < 20:
            blocking += 1
            print(f"       [缺失] 夹具规模不达门禁：需 ≥50 例 / ≥20 负样本，实得 {len(cases)} / {negatives}")
    rule_pack = Path(args.rule_pack)
    if rule_pack.is_file():
        try:
            pack = load_rule_pack(rule_pack)
            print(f"       [OK] 规则包：{rule_pack}（{pack.pack_id} v{pack.pack_version}）")
        except RulePackError as exc:
            blocking += 1
            print(f"       [缺失] 规则包不可用：{exc}")
    else:
        blocking += 1
        print(f"       [缺失] 规则包不存在：{rule_pack}")
    domain_root = find_domain_root(Path.cwd())
    print(f"       [{'OK' if domain_root else '提示'}] 语料资产层：{domain_root or '未找到（发布态正常）'}")

    print(f"[doctor] ④ 固定错误码：{', '.join(ALL_ERROR_CODES)}")
    print(f"[doctor] 结论：{'离线链路可用' if blocking == 0 else f'存在 {blocking} 项阻断问题'}")
    if blocking:
        print("[doctor] 修复后重跑：python -m infection_review.cli doctor")
    return 0 if blocking == 0 else 1


def _cmd_replay(args: argparse.Namespace) -> int:
    """从快照离线重放，只重跑缺失阶段。"""
    try:
        updated = load_sample(args.updated_sample) if args.updated_sample else None
        result = resume_from_snapshot(args.snapshot, updated_bundle=updated)
    except Exception as exc:
        print(f"[replay] 续跑失败：{exc}", file=sys.stderr)
        return 2
    out_path = Path(args.out) if args.out else Path("reports/replay") / f"{result['case_ref']}.json"
    _write_json(out_path, result)
    print(f"[replay] 已续跑：{args.snapshot} → {out_path}")
    print(f"[replay] 结论：{result['conclusion_draft']['status']}　复用快照：{'是' if result.get('resumed') else '否'}")
    return 0


def _cmd_export(args: argparse.Namespace) -> int:
    """单例或批量导出附录 B 表式 xlsx。"""
    from infection_review.cards.export import export_prefill_draft, export_registry

    if args.batch:
        report = run_batch(load_generated_cases(args.cases), concurrency=args.concurrency)
        print(f"[export] 批量判定 {report['total_cases']} 例：{report['counts']}")
        print(f"[export] 批跑报告：{args.batch}")
        return 0
    try:
        bundle = load_sample(args.sample)
    except SampleNotFoundError as exc:
        print(f"[export] 样例读取失败：{exc}", file=sys.stderr)
        return 2
    result = run_pipeline(bundle, out_dir=args.snapshot_dir)
    rules = result.get("rule_results") or {}
    outcome = export_registry(
        evidence=bundle,
        rules=rules,
        out_path=args.out,
        rule_version=args.rule_version,
    )
    prefill = export_prefill_draft(
        case_ref=result["case_ref"],
        fields=rules.get("registry", {}).get("values", {}),
        out_path=Path(args.out).parent / "prefill_draft.json",
    )
    print(f"[export] xlsx：{outcome['path']}（{outcome['columns']} 列，缺项 {len(outcome['missing'])} 项）")
    print(f"[export] 人工提交预填稿：{prefill}")
    return 0


def _cmd_batch(args: argparse.Namespace) -> int:
    report = run_batch(
        load_generated_cases(args.cases),
        concurrency=args.concurrency,
        report_path=args.out,
    )
    print(f"[batch] {report['total_cases']} 例，耗时 {report['elapsed_seconds']} s，成功率 {report['success_rate']}")
    print(f"[batch] 成功 {report['counts']['success']} / 挂起 {report['counts']['suspended']} / 失败 {report['counts']['failed']}")
    print(f"[batch] 报告：{args.out}")
    return 0 if report["counts"]["failed"] == 0 else 1


def _cmd_ui(args: argparse.Namespace) -> int:
    """启动桌面常驻工作台（可选交付面；无 DISPLAY 时给出明确提示）。"""
    try:
        from infection_review.desktop.app import run_app
    except ImportError as exc:
        print(f"[ui] PySide6 不可用：{exc}", file=sys.stderr)
        return 2
    return run_app(sample_dir=args.sample)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="infection-review",
        description="医院感染病例判定上报系统 —— 判定主路径与运维排障通道",
    )
    subparsers = parser.add_subparsers(dest="command")

    draft = subparsers.add_parser("draft", help="由脱敏样例生成判定说明草稿 JSON")
    draft.add_argument("--sample", default=DEFAULT_SAMPLE)
    draft.add_argument("--out", default=None)
    draft.add_argument("--stdout", action="store_true")
    draft.add_argument("--snapshot-dir", default="out/snapshots")
    draft.set_defaults(func=_cmd_draft)

    gold = subparsers.add_parser("gold", help="金标准对拍")
    gold.add_argument("--fixtures", default=DEFAULT_GOLD_DIR)
    gold.add_argument("--rule-pack", default=DEFAULT_RULE_PACK)
    gold.add_argument("--out", default=None)
    gold.set_defaults(func=_cmd_gold)

    doctor = subparsers.add_parser("doctor", help="环境自检：依赖 / 配置 / 语料 / 规则包")
    doctor.add_argument("--sample", default=DEFAULT_SAMPLE)
    doctor.add_argument("--gold-dir", default=DEFAULT_GOLD_DIR)
    doctor.add_argument("--rule-pack", default=DEFAULT_RULE_PACK)
    doctor.add_argument("--strict", action="store_true", help="缺任一院内端点凭据即以非 0 退出")
    doctor.set_defaults(func=_cmd_doctor)

    replay = subparsers.add_parser("replay", help="从快照离线回放，只重跑缺失阶段")
    replay.add_argument("snapshot", help="快照 JSON 路径")
    replay.add_argument("--updated-sample", default=None, help="补齐证据后的样例目录（可选）")
    replay.add_argument("--out", default=None)
    replay.set_defaults(func=_cmd_replay)

    export = subparsers.add_parser("export", help="导出附录 B 表式 xlsx 与人工提交预填稿")
    export.add_argument("--sample", default=DEFAULT_SAMPLE)
    export.add_argument("--out", default="out/registry_appendix_b.xlsx")
    export.add_argument("--rule-version", default="2026.11.1")
    export.add_argument("--snapshot-dir", default="out/snapshots")
    export.add_argument("--batch", default=None, help="批量导出时写批跑报告 JSON")
    export.add_argument("--cases", default="samples/generated/cases.json")
    export.add_argument("--concurrency", type=int, default=4)
    export.set_defaults(func=_cmd_export)

    batch = subparsers.add_parser("batch", help="200+ 例批量判定，单例失败不中断")
    batch.add_argument("--cases", default="samples/generated/cases.json")
    batch.add_argument("--concurrency", type=int, default=4)
    batch.add_argument("--out", default="reports/batch_run_report.json")
    batch.set_defaults(func=_cmd_batch)

    ui = subparsers.add_parser("ui", help="启动桌面三栏工作台（可选桌面交付面）")
    ui.add_argument("--sample", default=DEFAULT_SAMPLE)
    ui.set_defaults(func=_cmd_ui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        return 1
    handler: Any = args.func
    return handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
