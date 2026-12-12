#!/usr/bin/env python3
"""从 ``domain/`` 语料抽取金标准夹具（可重跑）。

用途：把「用例从哪来」这件事做成机器可核对的产物 —— 用例的输入、期望与
**逐字摘录**全部由本脚本从语料文件里取，不手抄、不编造。

    python3 scripts/build_gold_fixtures.py --domain-root ../../domain

抽取规则：

* 每个用例标注 ``basis.source_file``（语料文件）、``source_doc_no``（文号）、
  ``source_anchor``（锚点）与 ``source_excerpt``（逐字摘录）。
* ``input_origin`` 区分取数来源：``corpus_row``（语料表格行）、``corpus_case``
  （语料案例集条目）、``corpus_clause``（语料条文）、``rule_clause_derived``
  （由语料条文派生的合成输入，非语料原文）。
* 合成输入只允许复用语料里已经出现过的字段值（如 ``A09.9``、``急性阑尾炎``），
  以免把模型记忆混进金标准。

语料资产不在发布仓库内；本脚本是开发期工具，仓库里的 ``fixtures/gold/`` 是已落盘产物。
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any

DEFAULT_OUT_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "gold"

#: 语料资产层探针：用于从项目目录向上定位仓库根的 domain/
_DOMAIN_PROBE = "groupers/CHS-DRG分组逻辑.md"


def find_domain_root(start: Path) -> Path:
    """从项目目录向上找含 ``domain/groupers/CHS-DRG分组逻辑.md`` 的目录。"""
    for candidate in [start, *start.parents]:
        probe = candidate / "domain" / _DOMAIN_PROBE
        if probe.is_file():
            return candidate / "domain"
    raise FileNotFoundError(
        f"未找到 domain 资产层（探针 domain/{_DOMAIN_PROBE}）；请用 --domain-root 显式指定"
    )

SOURCES: dict[str, str] = {
    "chs_drg": "domain/groupers/CHS-DRG分组逻辑.md",
    "drg_cases": "domain/cases/drg_mdc_cases.json",
    "settlement_cases": "domain/cases/settlement_qc_cases.json",
    "rx_cases": "domain/cases/prescription_review_cases.json",
    "icd_dict": "domain/dictionaries/医保编码规则_ICD与药品.md",
    "settlement_dict": "domain/dictionaries/医保结算清单字段规范.md",
    "rx_rules": "domain/rules/处方审核规则体系.md",
    "fraud_rules": "domain/rules/医保违规负面清单.md",
    "writing_spec": "domain/corpus/records/mr_writing_spec_2010_病历书写基本规范.html",
    "settlement_js": "domain/corpus/settlement/settlement_list_js_江苏省贯彻结算清单修订通知含修订要点.txt",
}

DOC_NOS: dict[str, str] = {
    "chs_drg": "医保办发〔2019〕36号",
    "drg_cases": "医保办发〔2019〕36号",
    "settlement_cases": "医保办发〔2021〕34号",
    "rx_cases": "国卫办医发〔2018〕14号 / 卫生部令第53号",
    "icd_dict": "医保发〔2019〕55号",
    "settlement_dict": "医保办发〔2021〕34号",
    "rx_rules": "国卫办医发〔2018〕14号",
    "fraud_rules": "国务院令第735号 / 武汉市 10 大类负面清单",
    "writing_spec": "卫医政发〔2010〕11号",
    "settlement_js": "苏医保办发〔2021〕38号（贯彻医保办发〔2021〕34号）",
}


def read_text(path: Path) -> str:
    """语料里有 GB18030 落盘的 HTML，按需尝试编码。"""
    raw = path.read_bytes()
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style).*?</\1>", " ", text)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))
    return re.sub(r"\s+", "", text)


def raw_case_span(raw_text: str, case_id: str) -> str:
    """取语料 JSON 里某个 case 对象的**原始文本片段**（逐字）。"""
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


class Builder:
    def __init__(self, domain_root: Path, out_dir: Path) -> None:
        self.domain_root = domain_root
        self.out_dir = out_dir
        self.texts: dict[str, str] = {}
        self.sha: dict[str, str] = {}
        for key, relative in SOURCES.items():
            path = domain_root / relative.removeprefix("domain/")
            if not path.is_file():
                raise FileNotFoundError(f"语料缺失：{path}")
            raw = path.read_bytes()
            self.sha[relative] = hashlib.sha256(raw).hexdigest()
            self.texts[key] = read_text(path)
        self.pack = json.loads((out_dir.parent.parent / "rules" / "corpus_rule_pack.json").read_text(encoding="utf-8"))

    # -- 规则依据 ---------------------------------------------------------
    def rule_basis(self, rule_id: str) -> dict[str, Any]:
        """取规则包里某条规则的依据（来源文件 + 文号 + 锚点 + 逐字摘录）。"""
        basis = self.pack["rules"][rule_id]["basis"]
        return {
            "rule_source_file": basis["source_file"],
            "rule_doc_no": basis["doc_no"],
            "rule_anchor": basis["anchor"],
            "rule_excerpt": basis["excerpt"],
        }

    # -- 取摘录 ---------------------------------------------------------
    def excerpt(self, key: str, pattern: str) -> str:
        """按正则从语料取逐字摘录（取不到直接报错，不允许手写兜底）。"""
        match = re.search(pattern, self.texts[key], re.MULTILINE)
        if not match:
            raise LookupError(f"{SOURCES[key]} 里找不到摘录：{pattern}")
        return match.group(0)

    def basis(self, key: str, anchor: str, excerpt: str, **extra: Any) -> dict[str, Any]:
        payload = {
            "source_file": SOURCES[key],
            "source_doc_no": DOC_NOS[key],
            "source_anchor": anchor,
            "source_excerpt": excerpt,
            "input_origin": "corpus_clause",
            "source_sha256": self.sha[SOURCES[key]],
        }
        payload.update(extra)
        return payload

    # -- 用例 ------------------------------------------------------------
    def case(
        self,
        case_id: str,
        family: str,
        title: str,
        payload: dict[str, Any],
        verdict: str,
        check: str,
        detail: dict[str, Any],
        basis: dict[str, Any],
        corpus_expect: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        negative = verdict != "判定成立"
        fixture: dict[str, Any] = {
            "case_id": case_id,
            "family": family,
            "title": title,
            "input": payload,
            "expect": {"verdict": verdict, "check": check, "detail": detail},
            "negative": negative,
            "is_negative": negative,
            "sample_type": "negative" if negative else "positive",
        }
        if corpus_expect is not None:
            fixture["corpus_expect"] = corpus_expect
        fixture["basis"] = basis
        # 顶层镜像「来源文件 + 文号 + 锚点」：不解析嵌套 basis 也能直接读到出处
        for key in ("source_file", "source_doc_no", "source_anchor"):
            if basis.get(key):
                fixture[key] = basis[key]
        return fixture

    # -- F1：MDC 大类 → 感染相关判定 ------------------------------------
    def build_mdc_category(self) -> list[dict[str, Any]]:
        rows = re.findall(r"^\|\s*(\d+)\s*\|\s*(MDC[A-Z])\s*\|\s*([^|]+?)\s*\|$", self.texts["chs_drg"], re.M)
        if len(rows) != 26:
            raise AssertionError(f"MDC 全表应为 26 行，实得 {len(rows)}")
        related = {"MDCS", "MDCY"}
        fixtures = []
        for number, mdc, name in rows:
            excerpt = self.excerpt("chs_drg", rf"^\|\s*{number}\s*\|\s*{mdc}\s*\|.*$")
            is_related = mdc in related
            fixtures.append(
                self.case(
                    case_id=f"f1-{mdc.lower()}",
                    family="mdc_category",
                    title=f"{mdc} {name} 是否属感染相关大类",
                    payload={"mdc": mdc, "名称": name, "序号": int(number)},
                    verdict="判定成立" if is_related else "判不出",
                    check="感染相关类目判定",
                    detail={"mdc": mdc, "名称": name, "感染相关": is_related},
                    basis=self.basis(
                        "chs_drg",
                        f"§3 26 个 MDC 全表 第 {number} 行",
                        excerpt,
                        input_origin="corpus_row",
                        **self.rule_basis("R-MDC-CATEGORY"),
                    ),
                )
            )
        return fixtures

    # -- F2：先期分组与治疗方式分流 --------------------------------------
    def build_drg_pregroup(self) -> list[dict[str, Any]]:
        payload = json.loads(self.texts["drg_cases"])
        fixtures = []
        for case in payload["cases"]:
            span = raw_case_span(self.texts["drg_cases"], case["case_id"])
            expect = case["expect"]
            pregroup = {
                "drg-003": ("organ_transplant", "MDCA"),
                "drg-004": ("ventilator_over_96h", "MDCA"),
                "drg-005": ("age_under_29_days", "MDCP"),
                "drg-006": ("hiv_diagnosis", "MDCY"),
                "drg-007": ("severe_trauma", "MDCZ"),
            }.get(case["case_id"], (None, None))
            if pregroup[0]:
                detail = {
                    "先期分组": pregroup[0],
                    "先期MDC": pregroup[1],
                    "治疗方式": "先期分组（不适用外科/内科分流）",
                }
                verdict = "判定成立" if pregroup[1] == "MDCY" else "判不出"
            else:
                has_surgery = bool(case["input"].get("主要操作"))
                detail = {
                    "先期分组": None,
                    "治疗方式": "外科" if has_surgery else "内科",
                }
                verdict = "判不出"
            detail["感染相关"] = expect["MDC"] == "MDCY"
            fixtures.append(
                self.case(
                    case_id=f"f2-{case['case_id']}",
                    family="drg_pregroup",
                    title=f"{case['input'].get('主诊断')} → {expect['MDC']}（{expect['类型']}）",
                    payload=dict(case["input"]),
                    verdict=verdict,
                    check="先期分组与感染相关判定",
                    detail=detail,
                    basis=self.basis(
                        "drg_cases",
                        f"cases[{case['case_id']}]（依据 {case['basis']}）",
                        span,
                        input_origin="corpus_case",
                        **self.rule_basis("R-PREGROUP"),
                    ),
                    corpus_expect=expect,
                )
            )
        return fixtures

    # -- F3：上报报文 / 清单字段核对 -------------------------------------
    def build_report_field(self) -> list[dict[str, Any]]:
        payload = json.loads(self.texts["settlement_cases"])
        fixtures = []
        for case in payload["cases"]:
            span = raw_case_span(self.texts["settlement_cases"], case["case_id"])
            expect = case["expect"]
            passed = bool(expect["通过"])
            check = "全部通过" if passed else expect["校验"]
            rule_id = {
                "主诊断唯一性": "R-REPORT-MAIN-DIAG",
                "主手术操作唯一性": "R-REPORT-MAIN-DIAG",
                "离院方式联动": "R-REPORT-DISCHARGE",
                "名称与代码同时填报": "R-REPORT-NAME-CODE",
                "ICD-10 医保版结构": "R-ICD-STRUCTURE",
                "费用日期在住院期间": "R-REPORT-FEE-DATE",
                "诊断与性别匹配": "R-SEX-SPLIT",
                "分区互斥": "R-REPORT-ZONE",
            }[expect["校验"]]
            fixtures.append(
                self.case(
                    case_id=f"f3-{case['case_id']}",
                    family="report_field",
                    title=f"{expect['校验']}：{case['input']}",
                    payload=dict(case["input"]),
                    verdict="判定成立" if passed else "拒绝",
                    check=check,
                    detail={"失败项": []} if passed else {},
                    basis=self.basis(
                        "settlement_cases",
                        f"cases[{case['case_id']}]（依据 {case['basis']}）",
                        span,
                        input_origin="corpus_case",
                        **self.rule_basis(rule_id),
                    ),
                    corpus_expect=expect,
                )
            )

        # 派生用例：金额勾稽与清单必填（复用语料里已出现过的字段值）
        required = ["清单流水号", "医疗机构代码", "患者姓名", "主要诊断", "诊断代码", "入院时间", "出院时间"]
        base = {
            "填报字段": list(required),
            "清单流水号": "<LIST_REF>",
            "医疗机构代码": "<ORG_REF>",
            "患者姓名": "<NAME_REF>",
            "主要诊断": "急性阑尾炎",
            "诊断代码": "A09.9",
            "入院时间": "2026-03-01",
            "出院时间": "2026-03-10",
        }
        amount_ok = dict(
            base,
            金额合计=950.0,
            医保统筹基金支付=600.0,
            补充医疗保险支付=100.0,
            医疗救助支付=0.0,
            个人负担=250.0,
        )
        fixtures.append(
            self.case(
                case_id="f3-amount-consistent",
                family="report_field",
                title="金额勾稽一致且必填项齐全 → 校验通过",
                payload=amount_ok,
                verdict="判定成立",
                check="全部通过",
                detail={"失败项": []},
                basis=self.basis(
                    "settlement_js",
                    "二、准确把握清单修订事项及内容（勾稽关系）",
                    self.excerpt("settlement_js", r"金额合计=医保统筹基金支付\+补充医疗保险支付\+医疗救助支付\+个人负担，个人负担=其他支付\+个人支付"),
                    input_origin="rule_clause_derived",
                    **self.rule_basis("R-REPORT-AMOUNT"),
                ),
            )
        )
        amount_bad = dict(amount_ok, 金额合计=1000.0)
        fixtures.append(
            self.case(
                case_id="f3-amount-mismatch",
                family="report_field",
                title="金额合计与各分项合计不等 → 校验不通过",
                payload=amount_bad,
                verdict="拒绝",
                check="金额勾稽关系",
                detail={},
                basis=self.basis(
                    "settlement_js",
                    "二、准确把握清单修订事项及内容（勾稽关系）",
                    self.excerpt("settlement_js", r"金额合计=医保统筹基金支付\+补充医疗保险支付\+医疗救助支付\+个人负担，个人负担=其他支付\+个人支付"),
                    input_origin="rule_clause_derived",
                    **self.rule_basis("R-REPORT-AMOUNT"),
                ),
            )
        )
        missing_required = dict(amount_ok)
        missing_required["填报字段"] = [item for item in required if item != "清单流水号"]
        fixtures.append(
            self.case(
                case_id="f3-required-missing",
                family="report_field",
                title="清单必填项缺失（无清单流水号）→ 校验不通过",
                payload=missing_required,
                verdict="拒绝",
                check="清单必填项",
                detail={},
                basis=self.basis(
                    "settlement_js",
                    "二、准确把握清单修订事项及内容（必填项）",
                    self.excerpt("settlement_js", r"一是取消了选填项，清单全表均为必填项；"),
                    input_origin="rule_clause_derived",
                    **self.rule_basis("R-REPORT-REQUIRED"),
                ),
            )
        )
        return fixtures

    # -- F4：ICD-10 医保版结构校验 ---------------------------------------
    def build_icd_structure(self) -> list[dict[str, Any]]:
        fixtures = []
        for case_id, code, source_case, origin, verdict in [
            ("f4-a09-9", "A09.9", "qc-005", "corpus_case", "判定成立"),
            ("f4-j45", "J45", "qc-006", "corpus_case", "拒绝"),
            ("f4-a09", "A09", None, "rule_clause_derived", "拒绝"),
            ("f4-lower", "a099999", None, "rule_clause_derived", "拒绝"),
            ("f4-empty", "", None, "rule_clause_derived", "报错"),
        ]:
            if source_case:
                span = raw_case_span(self.texts["settlement_cases"], source_case)
                basis = self.basis(
                    "settlement_cases",
                    f"cases[{source_case}] 诊断代码字段",
                    span,
                    input_origin=origin,
                    **self.rule_basis("R-ICD-STRUCTURE"),
                )
                title = f"诊断代码 {code!r} 的结构校验"
            else:
                basis = self.basis(
                    "icd_dict",
                    "§1 疾病诊断编码（ICD-10 医保版）与 §5 应用要点（第一层结构校验）",
                    self.excerpt("icd_dict", r"\| 第 4 位 \| 亚目 \|.*"),
                    input_origin=origin,
                    **self.rule_basis("R-ICD-STRUCTURE"),
                )
                title = f"结构违规输入 {code!r} 的结构校验"
            fixtures.append(
                self.case(
                    case_id=case_id,
                    family="icd_structure",
                    title=title,
                    payload={"code": code},
                    verdict=verdict,
                    check="ICD-10 医保版结构",
                    detail={},
                    basis=basis,
                )
            )
        return fixtures

    # -- F5：证据齐备性与文书时效 ----------------------------------------
    def build_evidence_completeness(self) -> list[dict[str, Any]]:
        doc_excerpt = self.excerpt("writing_spec", r"住院病历内容包括[^。]*。")
        time_excerpt = self.excerpt(
            "writing_spec",
            r"入院记录、再次或多次入院记录应当于患者入院后24小时内完成；24小时内入出院记录应当于患者出院后24小时内完成",
        )
        full = ["入院记录", "病程记录", "医嘱单", "辅助检查报告单"]
        fixtures = []

        def make(case_id: str, title: str, payload: dict[str, Any], verdict: str, check: str, detail: dict[str, Any]) -> None:
            fixtures.append(
                self.case(
                    case_id=case_id,
                    family="evidence_completeness",
                    title=title,
                    payload=payload,
                    verdict=verdict,
                    check=check,
                    detail=detail,
                    basis=self._evidence_basis(doc_excerpt, time_excerpt),
                )
            )

        make(
            "f5-complete",
            "四类文书齐备且入院记录 24 小时内完成 → 可进入判定",
            {"路径": "普通住院", "文书清单": list(full), "入院记录完成小时": 12},
            "判定成立",
            "证据齐备性",
            {"路径": "普通住院", "缺失文书": []},
        )
        for case_id, missing, title in [
            ("f5-missing-progress-note", "病程记录", "缺病程记录 → 判不出"),
            ("f5-missing-lab-report", "辅助检查报告单", "缺辅助检查报告单 → 判不出"),
            ("f5-missing-orders", "医嘱单", "缺医嘱单 → 判不出"),
            ("f5-missing-admission", "入院记录", "缺入院记录 → 判不出"),
        ]:
            make(
                case_id,
                title,
                {"路径": "普通住院", "文书清单": [item for item in full if item != missing], "入院记录完成小时": 10},
                "判不出",
                "证据齐备性",
                {"路径": "普通住院", "缺失文书": [missing]},
            )
        make(
            "f5-admission-late",
            "入院记录入院后 30 小时完成 → 超过 24 小时时限，应拒收",
            {"路径": "普通住院", "文书清单": list(full), "入院记录完成小时": 30},
            "拒绝",
            "文书时效",
            {"路径": "普通住院", "完成小时": 30, "时限小时": 24},
        )
        make(
            "f5-short-stay-complete",
            "24 小时内入出院路径，24 小时入出院记录 12 小时内完成 → 可进入判定",
            {
                "路径": "24小时内入出院",
                "文书清单": ["24小时内入出院记录", "病程记录", "医嘱单", "辅助检查报告单"],
                "出院记录完成小时": 12,
            },
            "判定成立",
            "证据齐备性",
            {"路径": "24小时内入出院", "缺失文书": []},
        )
        make(
            "f5-short-stay-late",
            "24 小时内入出院路径，出院后 30 小时才完成记录 → 超过 24 小时时限，应拒收",
            {
                "路径": "24小时内入出院",
                "文书清单": ["24小时内入出院记录", "病程记录", "医嘱单", "辅助检查报告单"],
                "出院记录完成小时": 30,
            },
            "拒绝",
            "文书时效",
            {"路径": "24小时内入出院", "完成小时": 30, "时限小时": 24},
        )
        return fixtures

    def _evidence_basis(self, doc_excerpt: str, time_excerpt: str) -> dict[str, Any]:
        """F5 的依据：第十六条（文书清单）+ 第十七条（24 小时时限），两条都逐字取自语料。"""
        payload = self.basis(
            "writing_spec",
            "第三章 第十六条（住院病历内容清单）",
            doc_excerpt,
            input_origin="rule_clause_derived",
        )
        payload.update(self.rule_basis("R-EVIDENCE-DOC-SET"))
        payload["rule_anchor"] = "第三章 第十七条（入院记录与 24 小时内入出院记录的 24 小时时限）"
        payload["rule_excerpt"] = time_excerpt
        return payload

    # -- F6：用药证据规范性 / 适宜性 --------------------------------------
    def build_medication_evidence(self) -> list[dict[str, Any]]:
        payload = json.loads(self.texts["rx_cases"])
        wanted = {"rx-003": "拒绝", "rx-004": "拒绝", "rx-008": "需人工复核"}
        check_of = {"rx-003": "规范性审核", "rx-004": "适宜性审核第 1 项", "rx-008": "适宜性审核第 2 项"}
        rule_id_of = {
            "rx-003": "R-MED-NORMATIVE",
            "rx-004": "R-MED-SKIN-TEST",
            "rx-008": "R-MED-INDICATION",
        }
        fixtures = []
        for case in payload["cases"]:
            if case["case_id"] not in wanted:
                continue
            span = raw_case_span(self.texts["rx_cases"], case["case_id"])
            fixtures.append(
                self.case(
                    case_id=f"f6-{case['case_id']}",
                    family="medication_evidence",
                    title=f"{case['expect']['规则']}",
                    payload=dict(case["input"]),
                    verdict=wanted[case["case_id"]],
                    check=check_of[case["case_id"]],
                    detail={},
                    basis=self.basis(
                        "rx_cases",
                        f"cases[{case['case_id']}]（依据 {case['basis']}，confidence={case['confidence']}）",
                        span,
                        input_origin="corpus_case",
                        **self.rule_basis(rule_id_of[case["case_id"]]),
                    ),
                    corpus_expect=case["expect"],
                )
            )
        return fixtures

    # -- 输出 -------------------------------------------------------------
    def write(self, fixtures: list[dict[str, Any]]) -> dict[str, Any]:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        for stale in self.out_dir.glob("*.json"):
            stale.unlink()
        for fixture in fixtures:
            path = self.out_dir / f"{fixture['case_id']}.json"
            path.write_text(json.dumps(fixture, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        # 汇总副本：与逐例文件同内容，便于一次性读取；不是第二份数据源。
        (self.out_dir / "00-all-cases.json").write_text(
            json.dumps(fixtures, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

        by_family: dict[str, dict[str, int]] = {}
        for fixture in fixtures:
            bucket = by_family.setdefault(fixture["family"], {"total": 0, "negative": 0})
            bucket["total"] += 1
            if fixture["negative"]:
                bucket["negative"] += 1
        manifest = {
            "manifest_version": "1.0",
            "generated_by": "scripts/build_gold_fixtures.py",
            "domain_root": "domain/（仓库根）",
            "rule_pack": "rules/corpus_rule_pack.json",
            "counts": {
                "total": len(fixtures),
                "negative": sum(1 for fixture in fixtures if fixture["negative"]),
                "positive": sum(1 for fixture in fixtures if not fixture["negative"]),
                "by_family": by_family,
            },
            "layout": {
                "case_files": f"{self.out_dir.name}/<case_id>.json（每例一个文件）",
                "aggregate_file": f"{self.out_dir.name}/00-all-cases.json（同一批用例的汇总副本，内容与逐例文件一致）",
                "note": "counts.total 是**用例条数**（唯一口径），不是文件数；汇总副本不额外计例。",
            },
            "corpus_sources": [
                {"source_file": relative, "doc_no": DOC_NOS[key], "sha256": self.sha[relative]}
                for key, relative in SOURCES.items()
            ],
        }
        manifest_path = self.out_dir.parent / "gold_manifest.json"
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 domain/ 语料抽取金标准夹具")
    parser.add_argument("--domain-root", default=None, help="domain 资产层根目录（默认自动向上查找）")
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR), help="夹具输出目录")
    args = parser.parse_args(argv)

    builder = Builder(
        Path(args.domain_root) if args.domain_root else find_domain_root(Path(__file__).resolve().parents[1]),
        Path(args.out_dir),
    )
    fixtures = (
        builder.build_mdc_category()
        + builder.build_drg_pregroup()
        + builder.build_report_field()
        + builder.build_icd_structure()
        + builder.build_evidence_completeness()
        + builder.build_medication_evidence()
    )
    manifest = builder.write(fixtures)
    counts = manifest["counts"]
    print(f"[gold] 落盘 {counts['total']} 例（负样本 {counts['negative']}，正样本 {counts['positive']}）→ {builder.out_dir}")
    for family, bucket in sorted(counts["by_family"].items()):
        print(f"       {family}: {bucket['total']} 例（负样本 {bucket['negative']}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
