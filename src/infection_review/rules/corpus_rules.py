"""语料规则包加载与用例求值。

职责边界：

* **规则包**（``rules/corpus_rule_pack.json``）——人读语料条文后写下的确定性规则，
  每条带 ``basis``（来源文件 + 文号 + 锚点 + 逐字摘录）。规则包不含用例。
* **金标准用例**（``fixtures/gold/*.json``）——从 ``domain/`` 语料抽出的真实用例，
  每条带期望结论与来源标注。用例不参与规则推导，避免「用被测规则造数据」的自证循环。
* **本模块**——只做通用求值：读规则包 → 对一条用例给出结论。不认识具体用例编号。

结论词表（与金标准用例的 ``expect.verdict`` 一一对应）：

======================  ========================================================
``判定成立``            规则命中且要求成立
``判不出``              规则不足以支撑结论（不得给出判定/结论，须待人工或补料）
``拒绝``                硬校验不通过（不得填报/上报）
``报错``                输入本身不合法（缺字段/格式错误），调用方须先修输入
``需人工复核``          规则覆盖不到的判断，必须转人工，不得自动放行
======================  ========================================================
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: 规则包默认路径（相对项目根）
DEFAULT_RULE_PACK_PATH = Path("rules/corpus_rule_pack.json")

#: 判定成立
VERDICT_PASS = "判定成立"
#: 判不出（不给结论）
VERDICT_UNKNOWN = "判不出"
#: 拒绝（硬校验不通过）
VERDICT_REJECT = "拒绝"
#: 报错（输入不合法）
VERDICT_ERROR = "报错"
#: 需人工复核
VERDICT_MANUAL = "需人工复核"

#: 负样本结论词表：这些结论表示「不应给出正向判定 / 应被挡下」
NEGATIVE_VERDICTS = frozenset({VERDICT_UNKNOWN, VERDICT_REJECT, VERDICT_ERROR, VERDICT_MANUAL})

_HYPHEN_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


class RulePackError(RuntimeError):
    """规则包缺失或结构不合法。"""


@dataclass(frozen=True)
class RulePack:
    """版本化规则包。"""

    pack_id: str
    pack_version: str
    rules: dict[str, dict[str, Any]]
    known_gaps: tuple[str, ...]
    source_path: Path

    def rule(self, rule_id: str) -> dict[str, Any]:
        try:
            return self.rules[rule_id]
        except KeyError as exc:  # pragma: no cover - 配置错误路径
            raise RulePackError(f"规则包缺规则 {rule_id}") from exc

    def params(self, rule_id: str) -> dict[str, Any]:
        return dict(self.rule(rule_id).get("params") or {})


def load_rule_pack(path: str | Path = DEFAULT_RULE_PACK_PATH) -> RulePack:
    """读取规则包。"""
    pack_path = Path(path)
    if not pack_path.is_file():
        raise RulePackError(f"规则包不存在：{pack_path}")
    payload = json.loads(pack_path.read_text(encoding="utf-8"))
    rules = payload.get("rules")
    if not isinstance(rules, dict) or not rules:
        raise RulePackError(f"规则包 {pack_path} 没有 rules 段")
    return RulePack(
        pack_id=str(payload.get("pack_id", "")),
        pack_version=str(payload.get("pack_version", "")),
        rules=rules,
        known_gaps=tuple(payload.get("known_gaps") or ()),
        source_path=pack_path,
    )


# --------------------------------------------------------------------------
# 通用工具
# --------------------------------------------------------------------------


def _is_empty(value: Any, empty_markers: list[Any]) -> bool:
    """语料里「空」以字符串 "空" 表示缺项；统一按缺项处理。"""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in {str(marker) for marker in empty_markers if isinstance(marker, str)}
    return False


def _text_of(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(_text_of(item) for item in value)
    if isinstance(value, dict):
        return " ".join(_text_of(item) for item in value.values())
    return str(value)


def _age_in_days(inp: dict[str, Any]) -> float | None:
    """把语料输入里的年龄折算成天。"""
    age = inp.get("年龄")
    if age is None:
        return None
    try:
        years_or_days = float(age)
    except (TypeError, ValueError):
        return None
    unit = str(inp.get("年龄单位") or "岁").strip()
    if unit in {"天", "日", "days"}:
        return years_or_days
    return years_or_days * 365.0


def _ventilator_hours(inp: dict[str, Any]) -> tuple[float | None, bool]:
    """返回（小时数, 是否严格超过）。语料写法形如「超96小时」。"""
    raw = inp.get("呼吸机使用")
    if raw is None:
        return None, False
    text = str(raw)
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if not match:
        return None, False
    hours = float(match.group(1))
    strict = any(token in text for token in ("超", "超过", "大于", ">"))
    return hours, strict


# --------------------------------------------------------------------------
# 各族求值器
# --------------------------------------------------------------------------


def _eval_mdc_category(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """MDC 大类是否属感染相关类目。"""
    params = pack.params("R-MDC-CATEGORY")
    related = set(params.get("infection_related_categories") or ())
    mdc = str(case["input"].get("mdc", "")).strip()
    name = str(case["input"].get("名称", "")).strip()
    is_related = mdc in related
    return {
        "verdict": VERDICT_PASS if is_related else VERDICT_UNKNOWN,
        "check": "感染相关类目判定",
        "detail": {"mdc": mdc, "名称": name, "感染相关": is_related},
    }


def _eval_drg_pregroup(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """先期分组 + 治疗方式分流 + 感染相关判定。"""
    inp = case["input"]
    pregroup = pack.params("R-PREGROUP")
    type_params = pack.params("R-TREATMENT-TYPE")
    related = set(pack.params("R-MDC-CATEGORY").get("infection_related_categories") or ())

    hit_key: str | None = None
    hit_mdc: str | None = None
    hit_label: str | None = None
    for condition in pregroup.get("conditions") or ():
        match = condition.get("match") or {}
        matched = False
        if "fields" in match:
            token = str(match.get("contains", ""))
            for field in match["fields"]:
                if token and token in _text_of(inp.get(field)):
                    matched = True
                    break
        elif match.get("field") == "呼吸机使用":
            hours, strict = _ventilator_hours(inp)
            limit = float(match.get("number", 96))
            if hours is not None:
                # 语料写法「超96小时」本身即声明已超过 96 小时；写成具体小时数时按数值比较。
                matched = True if strict else hours > limit
        elif match.get("field") == "年龄":
            days = _age_in_days(inp)
            if days is not None:
                matched = days < float(match.get("days_limit", 29))
        if matched:
            hit_key = str(condition.get("key", ""))
            hit_mdc = str(condition.get("mdc", ""))
            hit_label = str(condition.get("label", ""))
            break

    detail: dict[str, Any] = {"先期分组": hit_key, "先期MDC": hit_mdc, "先期依据": hit_label}
    if hit_mdc is None:
        surgery_fields = type_params.get("surgery_fields") or ("主要操作",)
        has_surgery = any(not _is_empty(inp.get(field), ["空", "", None]) for field in surgery_fields)
        treatment_type = type_params.get("surgical_type", "外科") if has_surgery else type_params.get("medical_type", "内科")
        detail["治疗方式"] = treatment_type
        mdc = ""
    else:
        detail["治疗方式"] = "先期分组（不适用外科/内科分流）"
        mdc = hit_mdc

    infection_related = bool(mdc) and mdc in related
    detail["MDC"] = mdc
    detail["感染相关"] = infection_related
    return {
        "verdict": VERDICT_PASS if infection_related else VERDICT_UNKNOWN,
        "check": "先期分组与感染相关判定",
        "detail": detail,
    }


def _check_icd_structure(code: Any, params: dict[str, Any]) -> tuple[bool, str]:
    """ICD-10 医保版结构校验。"""
    if code is None or not str(code).strip():
        return False, "诊断代码为空，无法做结构校验"
    text = str(code).strip()
    dot_positions = [index for index, char in enumerate(text) if char == "."]
    if len(dot_positions) > 1:
        return False, "分隔点「.」至多出现一次"
    if dot_positions and dot_positions[0] != params.get("allow_single_dot_after_position", 3):
        return False, "分隔点只允许出现在类目与亚目之间（第 3 位之后）"
    alnum = text.replace(".", "")
    low, high = params.get("accept_alnum_length", [4, 6])
    if not low <= len(alnum) <= high:
        return False, f"去分隔点后长度为 {len(alnum)}，不在 {low}-{high} 位结构区间"
    if params.get("require_upper_leading_letter", True) and not ("A" <= alnum[0] <= "Z"):
        return False, "第 1 位必须是 1 位大写英文字母（类目）"
    if params.get("digits_after_leading_letter", True) and not alnum[1:].isdigit():
        return False, "第 2 位起必须均为阿拉伯数字（亚目与延拓区分码）"
    return True, "6 位 ICD-10 医保版结构合规（类目 3 位 + 亚目 1 位 + 延拓区分码 2 位）"


def _eval_report_field(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """上报报文 / 清单字段级核对。

    检查顺序固定（全部失败项都会列进 ``detail.失败项``，``check`` 取首条命中）：
    填报格式 → 编码结构 → 唯一性 → 联动 → 期间 → 业务 → 分区 → 必填 → 勾稽。
    """
    inp = case["input"]
    empty_markers = pack.params("R-REPORT-MAIN-DIAG").get("empty_markers") or ["空", "", None]

    failures: list[tuple[str, str]] = []

    # 名称与代码同时填报（填报格式）
    name_code = pack.params("R-REPORT-NAME-CODE")
    flag = str(inp.get(name_code.get("flag_field", "填报要求"), ""))
    if name_code.get("flag_contains", "") and name_code["flag_contains"] in flag:
        failures.append(("名称与代码同时填报", "填写疾病诊断、手术及操作项目时应当同时填写名称及代码"))
    elif "诊断名称" in inp and _is_empty(inp.get("诊断名称"), empty_markers):
        failures.append(("名称与代码同时填报", "诊断名称为空，仅有代码不得填报"))

    # 诊断代码结构
    if inp.get("诊断代码"):
        ok, reason = _check_icd_structure(inp.get("诊断代码"), pack.params("R-ICD-STRUCTURE"))
        if not ok:
            failures.append(("ICD-10 医保版结构", reason))

    # 主诊断唯一性
    if "出院诊断数" in inp or "主要诊断" in inp:
        if _is_empty(inp.get("主要诊断"), empty_markers):
            failures.append(("主诊断唯一性", "主诊断有且只有一个；出院诊断数=%s 时主要诊断为空" % inp.get("出院诊断数")))

    # 主手术操作唯一性
    if "手术操作数" in inp or "主要手术操作" in inp:
        count = inp.get("手术操作数")
        has_operations = isinstance(count, (int, float)) and count > 0
        if has_operations and _is_empty(inp.get("主要手术操作"), empty_markers):
            failures.append(("主手术操作唯一性", "手术操作不为空时主手术操作有且只有一个；手术操作数=%s" % count))

    # 离院方式联动
    linked = set(str(code) for code in pack.params("R-REPORT-DISCHARGE").get("linked_discharge_codes") or ())
    discharge = str(inp.get("离院方式", "")).strip()
    if discharge in linked:
        if _is_empty(inp.get("拟接收机构名称"), empty_markers) or _is_empty(inp.get("拟接收机构代码"), empty_markers):
            failures.append(("离院方式联动", "离院方式为 %s 时拟接收机构名称与代码必有值" % discharge))

    # 费用日期是否落在住院期间
    fee_params = pack.params("R-REPORT-FEE-DATE")
    admission = str(inp.get(fee_params.get("admission_key", "入院时间"), ""))
    discharge_at = str(inp.get(fee_params.get("discharge_key", "出院时间"), ""))
    for key, value in inp.items():
        if fee_params.get("fee_date_key_hint", "费用") not in key or "日期" not in key:
            continue
        fee_date = str(value)[:10]
        if not _HYPHEN_DATE.match(fee_date):
            continue
        if admission and fee_date < admission[:10]:
            failures.append(("费用日期在住院期间", "费用明细日期 %s 早于入院时间 %s" % (fee_date, admission[:10])))
        elif discharge_at and fee_date > discharge_at[:10]:
            failures.append(("费用日期在住院期间", "费用明细日期 %s 晚于出院时间 %s" % (fee_date, discharge_at[:10])))

    # 诊断与性别匹配
    sex = str(inp.get("患者性别", "")).strip()
    if sex == "男":
        female_only = pack.params("R-SEX-SPLIT").get("female_only_diagnoses") or []
        diagnosis = str(inp.get("诊断", ""))
        if diagnosis and diagnosis in female_only:
            failures.append(("诊断与性别匹配", "生殖系统诊断按性别分流，%s 属女性生殖系统诊断，患者性别为男" % diagnosis))

    # 分区互斥
    zone = pack.params("R-REPORT-ZONE")
    inpatient_type = str(inp.get(zone.get("inpatient_type_field", "住院医疗类型"), "")).strip()
    inpatient_zone = inp.get(zone.get("inpatient_zone_field", "住院诊疗信息"))
    if inpatient_type.startswith(str(zone.get("ordinary_inpatient_marker", "1"))):
        if _is_empty(inpatient_zone, empty_markers):
            failures.append(("分区互斥", "普通住院须填报住院诊疗信息"))
    elif inpatient_type.startswith(str(zone.get("day_surgery_marker", "2"))):
        if _is_empty(inpatient_zone, empty_markers):
            pass  # 日间手术住院诊疗信息可为空，不判不通过

    # 清单必填项（按报文自报的填报字段清单核对）
    required = pack.params("R-REPORT-REQUIRED").get("required_report_fields") or []
    carried = inp.get("填报字段")
    if required and carried is not None:
        missing = [field for field in required if field not in set(carried)]
        if missing:
            failures.append(("清单必填项", "清单全表均为必填项，缺：%s" % "、".join(missing)))

    # 金额勾稽
    amount = pack.params("R-REPORT-AMOUNT")
    total = inp.get(amount.get("amount_total_field", "金额合计"))
    components = amount.get("amount_components") or []
    if total is not None and all(item in inp for item in components):
        try:
            expected = sum(float(inp[item]) for item in components)
        except (TypeError, ValueError):
            expected = None
        if expected is not None and abs(float(total) - expected) > 1e-6:
            failures.append(("金额勾稽关系", "金额合计 %s ≠ 各分项合计 %s" % (total, expected)))
    personal = amount.get("personal_field", "个人负担")
    personal_parts = amount.get("personal_components") or []
    if personal in inp and all(item in inp for item in personal_parts):
        try:
            expected = sum(float(inp[item]) for item in personal_parts)
        except (TypeError, ValueError):
            expected = None
        if expected is not None and abs(float(inp[personal]) - expected) > 1e-6:
            failures.append(("金额勾稽关系", "%s %s ≠ 其他支付+个人支付 %s" % (personal, inp[personal], expected)))

    if failures:
        check, reason = failures[0]
        return {
            "verdict": VERDICT_REJECT,
            "check": check,
            "detail": {"失败项": [{"校验": name, "原因": text} for name, text in failures]},
        }
    return {"verdict": VERDICT_PASS, "check": "全部通过", "detail": {"失败项": []}}


def _eval_icd_structure(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """ICD-10 医保版结构校验（独立族）。"""
    params = pack.params("R-ICD-STRUCTURE")
    code = case["input"].get("code")
    if code is None or not str(code).strip():
        return {
            "verdict": VERDICT_ERROR,
            "check": "ICD-10 医保版结构",
            "detail": {"code": code, "原因": "诊断代码为空，无法做结构校验"},
        }
    ok, reason = _check_icd_structure(code, params)
    return {
        "verdict": VERDICT_PASS if ok else VERDICT_REJECT,
        "check": "ICD-10 医保版结构",
        "detail": {"code": code, "结论": reason},
    }


def _eval_evidence_completeness(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """证据齐备性 + 文书时效（判定第一道闸门）。"""
    inp = case["input"]
    doc_params = pack.params("R-EVIDENCE-DOC-SET")
    time_params = pack.params("R-EVIDENCE-TIMELINESS")
    required = list(doc_params.get("required_documents") or ())
    present = [str(item) for item in (inp.get("文书清单") or [])]
    path = str(inp.get("路径") or time_params.get("ordinary_path", "普通住院"))

    if path == time_params.get("short_stay_path", "24小时内入出院"):
        required = [item for item in required if item != "入院记录"]
        limit = float(time_params.get("discharge_record_limit_hours", 24))
        elapsed = inp.get("出院记录完成小时")
        limit_label = "24 小时内入出院记录应当于患者出院后 24 小时内完成"
    else:
        limit = float(time_params.get("admission_record_limit_hours", 24))
        elapsed = inp.get("入院记录完成小时")
        limit_label = "入院记录、再次或多次入院记录应当于患者入院后 24 小时内完成"

    if elapsed is not None and float(elapsed) > limit:
        return {
            "verdict": VERDICT_REJECT,
            "check": "文书时效",
            "detail": {"路径": path, "完成小时": elapsed, "时限小时": limit, "依据": limit_label},
        }

    missing = [item for item in required if item not in present]
    if missing:
        return {
            "verdict": VERDICT_UNKNOWN,
            "check": "证据齐备性",
            "detail": {"路径": path, "缺失文书": missing, "处理": "列为待补项，缺料期间不产出判定结论"},
        }
    return {
        "verdict": VERDICT_PASS,
        "check": "证据齐备性",
        "detail": {"路径": path, "缺失文书": [], "已齐文书": required},
    }


def _eval_medication_evidence(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """用药证据规范性 / 适宜性（拦截与人工复核分流）。"""
    inp = case["input"]
    normative = pack.params("R-MED-NORMATIVE")
    skin_test = pack.params("R-MED-SKIN-TEST")
    indication = pack.params("R-MED-INDICATION")

    usage = str(inp.get("处方用法用量", "")).strip()
    if usage in (normative.get("vague_usage") or ()):
        return {
            "verdict": VERDICT_REJECT,
            "check": "规范性审核",
            "detail": {"用法用量": usage, "依据": "用法用量表述清楚，不得用「遵医嘱」「自用」含糊字句"},
        }

    drug = str(inp.get("药品", "")).strip()
    if drug in (skin_test.get("skin_test_required_drugs") or ()) and str(
        inp.get("皮试结果", "")
    ).strip() == str(skin_test.get("skin_test_missing_marker", "未注明")):
        return {
            "verdict": VERDICT_REJECT,
            "check": "适宜性审核第 1 项",
            "detail": {"药品": drug, "皮试结果": inp.get("皮试结果"), "依据": "规定必须做皮试的药品，是否注明过敏试验及结果判定"},
        }

    if inp.get("临床诊断") and inp.get("处方药品"):
        return {
            "verdict": VERDICT_MANUAL,
            "check": "适宜性审核第 2 项",
            "detail": {
                "临床诊断": inp.get("临床诊断"),
                "处方药品": inp.get("处方药品"),
                "依据": indication.get("indication_fallback_note", ""),
            },
        }

    return {"verdict": VERDICT_PASS, "check": "用药证据", "detail": {"药品": drug or inp.get("处方药品")}}


_DISPATCH = {
    "mdc_category": _eval_mdc_category,
    "drg_pregroup": _eval_drg_pregroup,
    "report_field": _eval_report_field,
    "icd_structure": _eval_icd_structure,
    "evidence_completeness": _eval_evidence_completeness,
    "medication_evidence": _eval_medication_evidence,
}


def evaluate_case(case: dict[str, Any], pack: RulePack) -> dict[str, Any]:
    """对一条金标准用例求值，返回 ``verdict`` / ``check`` / ``detail``。"""
    family = str(case.get("family", ""))
    handler = _DISPATCH.get(family)
    if handler is None:
        raise RulePackError(f"未知用例族：{family}")
    return handler(case, pack)
