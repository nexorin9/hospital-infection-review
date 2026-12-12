#!/usr/bin/env python3
"""按 plan.md §6 的数据阶梯生成可重跑的验证数据（离线、无网络依赖）。

产物：
1. samples/rules_golden/official_golden.json —— 逐条带出处/文号/锚点/逐字摘录的条文基准；
2. samples/generated/cases.json —— 220 例脱敏样例（占位符主键、四路证据）；
3. samples/synthea/*.json —— Synthea 导出格式（encounters/observations/procedures/medications）的 520 条规模语料。

真实性声明：① official_golden 的 17 条来自本仓库 domain/ 的公开公文原文，逐字摘录，
脚本会校验摘录确实出现在源文件；② WS/T 857/312 原文不在 domain/，其派生条目明确标为
``spec_derived``（来源 spec.md），不得冒充官方逐字条文；③ Synthea 语料因本机没有 Java
运行时，生成的是 Synthea 导出 schema 的本地合成数据，明确标 ``synthetic_schema_compatible``，
不宣称是 Synthea 引擎真实输出。

断网降级：全部数据由本仓库已有语料 + 固定种子生成，不发起任何网络请求。
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import date, timedelta
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _find_domain_root() -> Path:
    probe = "groupers/CHS-DRG分组逻辑.md"
    for candidate in (PROJECT_ROOT, *PROJECT_ROOT.parents):
        if (candidate / "domain" / probe).is_file():
            return candidate / "domain"
    return PROJECT_ROOT.parent / "domain"


DOMAIN_ROOT = _find_domain_root()
RULE_PACK = PROJECT_ROOT / "rules" / "corpus_rule_pack.json"
GOLDEN_DIR = PROJECT_ROOT / "samples" / "rules_golden"
GENERATED_DIR = PROJECT_ROOT / "samples" / "generated"
SYNTHEA_DIR = PROJECT_ROOT / "samples" / "synthea"

# WS/T 标准原文不在 domain/，以下条目来自 spec.md 的产品口径，不可冒充官方逐字条文。
SPEC_DERIVED = [
    ("G-WST-857-48H", "48 小时判定窗", "无明确潜伏期者，入院 48 h 以后发生的感染计入医院感染，临界含", "spec.md §7 / §12"),
    ("G-WST-857-14D", "14 天重复感染窗", "同一患者同一部位 14 d 内再次感染按同一事件合并", "spec.md §8 / §12"),
    ("G-WST-857-APP-A", "附录 A 感染部位分类", "部位分类映射为枚举值，命中多条取最具体并记录次选", "spec.md §12"),
    ("G-WST-312-APP-B", "附录 B 字段集", "监测登记表字段即 W1 上报报文主体", "spec.md §3 / §4"),
    ("G-WST-312-B1", "式 B.1 发病率", "发病率 = 感染例次 / 同期住院患者数 × 100%", "spec.md §12"),
    ("G-WST-312-B2", "式 B.2 例次发病率", "例次发病率 = 感染例次数 / 同期住院患者数 × 100%", "spec.md §12"),
]


def _read_text(path: Path) -> str:
    raw = path.read_bytes()
    for encoding in ("utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _normalize(text: str) -> str:
    return "".join(text.split())


def build_golden() -> list[dict]:
    """官方条文摘录（逐字校验）+ spec 派生条目（诚实标注）。"""
    pack = json.loads(RULE_PACK.read_text(encoding="utf-8"))
    entries: list[dict] = []
    for rule_id, rule in pack["rules"].items():
        basis = rule["basis"]
        relative = str(basis["source_file"]).removeprefix("domain/")
        source = DOMAIN_ROOT / relative
        if not source.is_file():
            raise SystemExit(f"语料文件不存在：{source}")
        excerpt = str(basis["excerpt"])
        if _normalize(excerpt) not in _normalize(_read_text(source)):
            raise SystemExit(f"逐字摘录未命中语料：{rule_id} ← {excerpt[:40]}")
        entries.append(
            {
                "id": f"G-{rule_id}",
                "source_kind": "official_corpus_verbatim",
                "rule_id": rule_id,
                "statement": rule["statement"],
                "source_file": basis["source_file"],
                "doc_no": basis["doc_no"],
                "anchor": basis["anchor"],
                "excerpt": excerpt,
                "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
            }
        )
    vectors = {
        "G-WST-857-48H": (
            {"admission_at": "2026-01-01T08:00:00", "onset_at": "2026-01-03T08:00:00"},
            {"included": True, "delta_minutes": 0},
        ),
        "G-WST-857-14D": (
            {"first_date": "2026-01-01", "second_date": "2026-01-15"},
            {"same_event": True, "delta_days": 14},
        ),
        "G-WST-857-APP-A": (
            {"text": "术后第3天切口红肿渗液", "locator": "EMR:DOC-1:§2"},
            {"infection_site": "手术切口"},
        ),
        "G-WST-312-APP-B": (
            {"fields": ["监测月份", "住院号", "病原体"]},
            {"fields": ["监测月份", "住院号", "病原体"]},
        ),
        "G-WST-312-B1": (
            {"numerator": 3, "denominator": 100},
            {"computable": True, "rate": 3.0},
        ),
        "G-WST-312-B2": (
            {"numerator": 5, "denominator": 200, "formula": "R-FORMULA-B2"},
            {"computable": True, "rate": 2.5},
        ),
    }
    for entry_id, title, statement, source in SPEC_DERIVED:
        entries.append(
            {
                "id": entry_id,
                "source_kind": "spec_derived",
                "title": title,
                "statement": statement,
                "source_file": source,
                "doc_no": "待官方原文核对",
                "anchor": source,
                "excerpt": statement,
                "sha256": None,
                "test_vector": vectors[entry_id][0],
                "expected": vectors[entry_id][1],
            }
        )
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    (GOLDEN_DIR / "official_golden.json").write_text(
        json.dumps(
            {
                "generated_by": "scripts/build_data_ladder.py",
                "counts": {
                    "total": len(entries),
                    "official_corpus_verbatim": sum(e["source_kind"] == "official_corpus_verbatim" for e in entries),
                    "spec_derived": sum(e["source_kind"] == "spec_derived" for e in entries),
                },
                "entries": entries,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return entries


def build_samples(count: int = 220) -> list[dict]:
    """固定种子生成脱敏样例；主键全是占位符，不出现拟真姓名/住院号/批号。"""
    rng = random.Random(20261117)
    organisms = ["金黄色葡萄球菌", "大肠埃希菌", "肺炎克雷伯菌", "铜绿假单胞菌"]
    sites = ["尿液", "痰液", "血液", "切口分泌物"]
    docs = ["日常病程记录", "首次病程记录", "手术记录"]
    cases: list[dict] = []
    for index in range(1, count + 1):
        case_ref = f"GEN-{index:04d}"
        encounter_ref = f"<ENCOUNTER_REF_{index:04d}>"
        day = date(2026, 1, 1) + timedelta(days=(index % 28))
        specimen = rng.choice(sites)
        case = {
            "manifest": {
                "case_ref": case_ref,
                "encounter_ref": encounter_ref,
                "dept": ["呼吸内科", "普外科", "泌尿外科", "重症医学科"][index % 4],
                "admission_at": f"{day.isoformat()}T08:00:00",
                "discharge_at": f"{(day + timedelta(days=12)).isoformat()}T10:00:00",
                "trigger": "LIS 微生物阳性",
                "name": "<PATIENT_REF>",
                "inpatient_no": "<INPATIENT_REF>",
            },
            "lis": {
                "results": [
                    {
                        "specimen_no": f"<SPECIMEN_REF_{index:04d}>",
                        "encounter_id": encounter_ref,
                        "specimen_site": specimen,
                        "organism": rng.choice(organisms),
                        "specimen_date": str(day + timedelta(days=3)),
                        "report_date": str(day + timedelta(days=5)),
                        "antibiotic_susceptibility": "已回传" if index % 3 else "",
                    }
                ]
            },
            "emr": {
                "documents": [
                    {
                        "document_id": f"<DOC_REF_{index:04d}>",
                        "encounter_id": encounter_ref,
                        "doc_type": rng.choice(docs),
                        "authored_at": f"{day.isoformat()}T14:00:00",
                        "section": "病程叙述",
                        "body_text": "术后第3天切口红肿渗液，伴发热。",
                    }
                ]
            },
            "his": {
                "orders": [
                    {
                        "order_no": f"<ORDER_REF_{index:04d}>",
                        "order_type": ["置管", "抗菌药", "激素"][index % 3],
                        "start_at": f"{day.isoformat()}T09:00:00",
                        "stop_at": "",
                        "encounter_id": encounter_ref,
                    }
                ]
            },
            "or": {
                "record": {
                    "operation_no": f"<OPERATION_REF_{index:04d}>",
                    "operation_date": str(day + timedelta(days=1)),
                    "incision_type": ["Ⅰ类", "Ⅱ类", "Ⅲ类"][index % 3],
                    "endoscope_used": bool(index % 2),
                    "asa_score": index % 3 + 1,
                    "surgeon_code": "<SURGEON_REF>",
                    "encounter_id": encounter_ref,
                }
            },
        }
        cases.append(case)
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    (GENERATED_DIR / "cases.json").write_text(
        json.dumps({"generated_by": "scripts/build_data_ladder.py", "count": len(cases), "cases": cases}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return cases


def build_synthea(count: int = 520) -> dict[str, list[dict]]:
    """Synthea 导出 schema 的本地合成规模语料（无 Java/网络依赖）。"""
    rng = random.Random(20251206)
    encounters: list[dict] = []
    observations: list[dict] = []
    procedures: list[dict] = []
    medications: list[dict] = []
    start = date(2025, 1, 1)
    for index in range(1, count + 1):
        encounter_id = f"synthetic-encounter-{index:04d}"
        patient_id = f"synthetic-patient-{((index - 1) // 2) + 1:04d}"
        day = start + timedelta(days=index % 300)
        encounters.append(
            {
                "id": encounter_id,
                "patient_id": patient_id,
                "type": " inpatient ",
                "start_time": f"{day.isoformat()}T08:00:00",
                "end_time": f"{(day + timedelta(days=6)).isoformat()}T10:00:00",
                "reason_description": "Synthetic encounter for scale regression",
            }
        )
        observations.append(
            {
                "id": f"synthetic-observation-{index:04d}",
                "patient_id": patient_id,
                "encounter_id": encounter_id,
                "type": "Culture",
                "description": rng.choice(["Bacterial culture positive", "Culture negative"]),
                "date": f"{day.isoformat()}T09:30:00",
            }
        )
        if index % 3 == 0:
            procedures.append(
                {
                    "id": f"synthetic-procedure-{index:04d}",
                    "patient_id": patient_id,
                    "encounter_id": encounter_id,
                    "description": "Surgical procedure",
                    "date": f"{day.isoformat()}T11:00:00",
                }
            )
        if index % 2 == 0:
            medications.append(
                {
                    "id": f"synthetic-medication-{index:04d}",
                    "patient_id": patient_id,
                    "encounter_id": encounter_id,
                    "description": "Antimicrobial agent",
                    "start_time": f"{day.isoformat()}T12:00:00",
                }
            )
    SYNTHEA_DIR.mkdir(parents=True, exist_ok=True)
    corpus = {
        "encounters": encounters,
        "observations": observations,
        "procedures": procedures,
        "medications": medications,
        "provenance": {
            "source_kind": "synthetic_schema_compatible",
            "note": "本机无 Java/Synthea 运行时；按 Synthea 导出 schema 本地合成，非 Synthea 引擎输出",
            "license_note": "生成脚本与数据为本仓库自有，不复制 Synthea 代码",
        },
    }
    for name, rows in corpus.items():
        if isinstance(rows, list):
            (SYNTHEA_DIR / f"{name}.json").write_text(
                json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8"
            )
    (SYNTHEA_DIR / "provenance.json").write_text(
        json.dumps(corpus["provenance"], ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return corpus


def build_boundary_samples() -> list[dict]:
    """实体绑定 + 48 h / 14 d 边界样例（均为占位符主键）。"""
    cases = [
        {"case_ref": "BND-001", "kind": "同住院号两次住院", "manifest": {"encounter_ref": "<ENC_A>", "inpatient_no": "<INPATIENT_A>"}, "lis": {"results": [{"encounter_id": "<ENC_A>"}, {"encounter_id": "<ENC_B>", "inpatient_no": "<INPATIENT_A>"}]}},
        {"case_ref": "BND-002", "kind": "姓名相同不同住院号", "manifest": {"name": "<PATIENT_REF>", "encounter_ref": "<ENC_C>"}, "lis": {"results": [{"encounter_id": "<ENC_D>", "name": "<PATIENT_REF>"}]}},
        {"case_ref": "BND-003", "kind": "病原体别名", "manifest": {"encounter_ref": "<ENC_E>"}, "lis": {"results": [{"organism": "MRSA", "specimen_date": "2026-01-01", "specimen_no": "<S1>"}, {"organism": "金葡菌", "specimen_date": "2026-01-05", "specimen_no": "<S2>"}]}},
        {"case_ref": "BND-004", "kind": "标本部位与感染部位不符", "manifest": {"encounter_ref": "<ENC_F>"}, "lis": {"results": [{"specimen_site": "尿液"}]}, "emr": {"documents": [{"body_text": "切口红肿渗液"}]}},
        {"case_ref": "WIN-48-EXACT", "kind": "48h 整", "manifest": {"admission_at": "2026-01-01T08:00:00"}, "onset_at": "2026-01-03T08:00:00"},
        {"case_ref": "WIN-47H59", "kind": "47h59min", "manifest": {"admission_at": "2026-01-01T08:00:00"}, "onset_at": "2026-01-03T07:59:00"},
        {"case_ref": "WIN-49H", "kind": "49h", "manifest": {"admission_at": "2026-01-01T08:00:00"}, "onset_at": "2026-01-03T09:00:00"},
        {"case_ref": "WIN-14-13D", "kind": "13 天", "first_date": "2026-01-01", "second_date": "2026-01-14"},
        {"case_ref": "WIN-14-14D", "kind": "14 天整", "first_date": "2026-01-01", "second_date": "2026-01-15"},
        {"case_ref": "WIN-14-15D", "kind": "15 天", "first_date": "2026-01-01", "second_date": "2026-01-16"},
    ]
    (PROJECT_ROOT / "samples" / "boundary_cases.json").write_text(
        json.dumps({"generated_by": "scripts/build_data_ladder.py", "cases": cases}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return cases


def main() -> int:
    golden = build_golden()
    cases = build_samples()
    corpus = build_synthea()
    boundary = build_boundary_samples()
    print(f"[data-ladder] golden {len(golden)} 条（官方逐字 {sum(e['source_kind'] == 'official_corpus_verbatim' for e in golden)}）")
    print(f"[data-ladder] 脱敏样例 {len(cases)} 例 → samples/generated/cases.json")
    print(f"[data-ladder] Synthea-schema 语料 {len(corpus['encounters'])} encounters → samples/synthea/")
    print(f"[data-ladder] 边界样例 {len(boundary)} 例 → samples/boundary_cases.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
