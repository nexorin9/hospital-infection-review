"""金标准夹具的加载、求值与语料溯源核对。

夹具来自 ``fixtures/gold/*.json``（每例一个文件），由
``scripts/build_gold_fixtures.py`` 从 ``domain/`` 语料抽取生成。

本模块提供三件事：

1. **加载**——把夹具读成用例列表；
2. **求值**——用 ``rules/corpus_rule_pack.json`` 的规则层对每条用例求结论；
3. **溯源核对**——把用例标注的 ``source_excerpt`` / ``rule_excerpt`` 拿回语料文件
   里逐字比对，并核对语料文件的 sha256，确认「来源」不是嘴上说说。
"""

from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any

from infection_review.rules.corpus_rules import RulePack, evaluate_case, load_rule_pack

#: 金标准夹具目录（相对项目根）
GOLD_DIR = Path("fixtures/gold")
#: 夹具清单文件
GOLD_MANIFEST = Path("fixtures/gold_manifest.json")
#: 语料资产层探针
DOMAIN_PROBE = "groupers/CHS-DRG分组逻辑.md"


class GoldFixtureError(RuntimeError):
    """夹具缺失或结构不合法。"""


def find_domain_root(start: Path | None = None) -> Path | None:
    """从给定目录向上找仓库里的 ``domain/`` 资产层；找不到返回 ``None``。

    发布出去的仓库不含 ``domain/``（那是仓库级资产层，不是项目产物），
    找不到时溯源核对应当跳过而不是失败。
    """
    base = (start or Path(__file__).resolve().parents[2]).resolve()
    for candidate in [base, *base.parents]:
        probe = candidate / "domain" / DOMAIN_PROBE
        if probe.is_file():
            return candidate / "domain"
    return None


def load_cases(gold_dir: str | Path = GOLD_DIR) -> list[dict[str, Any]]:
    """读取全部金标准用例（每例一个 JSON 文件；汇总副本不重复计入）。"""
    root = Path(gold_dir)
    if not root.is_dir():
        raise GoldFixtureError(f"金标准夹具目录不存在：{root}")
    cases: list[dict[str, Any]] = []
    for path in sorted(root.glob("*.json")):
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            continue  # 汇总副本（00-all-cases.json），不重复计例
        if not isinstance(payload, dict) or "case_id" not in payload:
            raise GoldFixtureError(f"夹具 {path} 缺 case_id")
        payload.setdefault("source_file_name", path.name)
        cases.append(payload)
    return cases


def load_aggregate(gold_dir: str | Path = GOLD_DIR) -> list[dict[str, Any]]:
    """读取汇总副本（与逐例文件同内容）。"""
    path = Path(gold_dir) / "00-all-cases.json"
    if not path.is_file():
        return []
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, list) else []


def load_manifest(manifest_path: str | Path = GOLD_MANIFEST) -> dict[str, Any]:
    path = Path(manifest_path)
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def raw_case_span(raw_text: str, case_id: str) -> str:
    """取语料 JSON 里某个 case 对象的**原始文本片段**（逐字，含缩进）。"""
    marker = f'"case_id": "{case_id}"'
    index = raw_text.find(marker)
    if index < 0:
        raise KeyError(f"语料里找不到 {case_id}")
    start = raw_text.rfind("{", 0, index)
    depth = 0
    in_string = False
    escape = False
    for pos in range(start, len(raw_text)):
        char = raw_text[pos]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return raw_text[start : pos + 1]
    raise ValueError(f"{case_id} 的对象未闭合")


def normalize(text: str) -> str:
    """归一化用于摘录比对：去 HTML 标签、去全部空白。"""
    stripped = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    stripped = html.unescape(re.sub(r"(?s)<[^>]+>", " ", stripped))
    return re.sub(r"\s+", "", stripped)


def _corpus_text(domain_root: Path, relative: str) -> str:
    path = domain_root / relative.removeprefix("domain/")
    raw = path.read_bytes()
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def check_provenance(case: dict[str, Any], domain_root: Path) -> list[str]:
    """核对一条用例的语料溯源；返回问题清单（空清单表示通过）。"""
    problems: list[str] = []
    basis = case.get("basis") or {}
    for field, file_key, excerpt_key in (
        ("source_file", "source_file", "source_excerpt"),
        ("rule_source_file", "rule_source_file", "rule_excerpt"),
    ):
        relative = basis.get(file_key)
        if not relative:
            continue
        excerpt = basis.get(excerpt_key)
        if not excerpt:
            problems.append(f"{field} 存在但缺少 {excerpt_key}")
            continue
        path = domain_root / relative.removeprefix("domain/")
        if not path.is_file():
            problems.append(f"语料文件不存在：{relative}")
            continue
        raw = path.read_bytes()
        expected_sha = basis.get("source_sha256")
        if expected_sha and field == "source_file":
            actual_sha = hashlib.sha256(raw).hexdigest()
            if actual_sha != expected_sha:
                problems.append(f"语料文件 sha256 不一致：{relative}（期望 {expected_sha[:12]}，实得 {actual_sha[:12]}）")
        if normalize(excerpt) not in normalize(_corpus_text(domain_root, relative)):
            problems.append(f"摘录在语料文件中逐字不存在：{relative} ← {excerpt[:40]}")
    return problems


def evaluate_all(cases: list[dict[str, Any]], pack: RulePack) -> list[dict[str, Any]]:
    """对全部用例求值，返回逐例结果。"""
    results = []
    for case in cases:
        outcome = evaluate_case(case, pack)
        expect = case.get("expect") or {}
        mismatches: list[str] = []
        if outcome["verdict"] != expect.get("verdict"):
            mismatches.append(f"verdict 期望 {expect.get('verdict')} 实得 {outcome['verdict']}")
        if expect.get("check") and outcome["check"] != expect["check"]:
            mismatches.append(f"check 期望 {expect['check']} 实得 {outcome['check']}")
        for key, value in (expect.get("detail") or {}).items():
            actual = outcome["detail"].get(key)
            if actual != value:
                mismatches.append(f"detail.{key} 期望 {value!r} 实得 {actual!r}")
        results.append(
            {
                "case_id": case.get("case_id"),
                "family": case.get("family"),
                "negative": bool(case.get("negative")),
                "expected": expect.get("verdict"),
                "actual": outcome["verdict"],
                "check": outcome["check"],
                "passed": not mismatches,
                "mismatches": mismatches,
                "outcome": outcome,
            }
        )
    return results


def check_rule_pack_provenance(pack: RulePack, domain_root: Path) -> list[str]:
    """核对规则包每条规则的依据摘录在语料文件中逐字存在。"""
    problems: list[str] = []
    for rule_id, rule in pack.rules.items():
        basis = rule.get("basis") or {}
        relative = basis.get("source_file")
        excerpt = basis.get("excerpt")
        if not relative or not excerpt:
            problems.append(f"规则 {rule_id} 缺 basis.source_file 或 basis.excerpt")
            continue
        path = domain_root / relative.removeprefix("domain/")
        if not path.is_file():
            problems.append(f"规则 {rule_id} 的语料文件不存在：{relative}")
            continue
        if normalize(excerpt) not in normalize(_corpus_text(domain_root, relative)):
            problems.append(f"规则 {rule_id} 的摘录在语料中逐字不存在：{excerpt[:40]}")
    return problems


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    """汇总求值结果。"""
    failed = [item for item in results if not item["passed"]]
    return {
        "total": len(results),
        "negative": sum(1 for item in results if item["negative"]),
        "positive": sum(1 for item in results if not item["negative"]),
        "failed": len(failed),
        "failed_cases": failed,
    }
