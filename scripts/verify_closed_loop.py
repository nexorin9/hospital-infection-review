"""T26 端到端闭环验收：阳性结果 → 证据包 → 判定草稿 → 人工确认 →
W1 上报 → 回执号回写 EMR → 台账按病例号反查判定链。

全部走本地协议替身与脱敏样例，不连真实生产系统、不需要真实凭据。
台账使用内存 SQLite，验收结束不留运行时文件。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from infection_review.connectors.hais import EmrReceiptWriter, HaisReportWriter, report_and_writeback
from infection_review.evidence.sample_io import load_sample
from infection_review.ledger import db
from infection_review.ledger.audit import record_audit
from infection_review.ledger.queries import chain
from infection_review.pipeline.runner import run_pipeline


def main() -> int:
    sample = PROJECT_ROOT / "samples" / "case_001"
    bundle = load_sample(sample)
    result = run_pipeline(bundle, out_dir=str(PROJECT_ROOT / "out" / "snapshots"))
    case_ref = str(result["case_ref"])
    if not result.get("evidence_refs"):
        raise SystemExit("闭环失败：判定草稿没有证据引用")

    conn = db.connect(":memory:")
    db.enqueue_case(conn, case_ref, dept="普通外科", trigger="检验科微生物阳性")
    db.set_state_direct(conn, case_ref, "待人工复核")
    record_audit(
        conn, case_ref, "ingest", actor="lis",
        payload={"encounter_ref": bundle["manifest"]["encounter_ref"], "specimen_date": "2025-03-10"},
    )
    record_audit(
        conn, case_ref, "model", actor="gateway",
        model="rule-fallback", prompt_hash="closed-loop", schema_version="1.0",
        latency_ms=0, usage={"total_tokens": 0},
    )

    w1_calls: list[httpx.Request] = []
    w2_calls: list[httpx.Request] = []

    def w1_handler(request: httpx.Request) -> httpx.Response:
        w1_calls.append(request)
        return httpx.Response(200, json={"receipt_no": "R-LOOP-001", "reported_at": "2025-03-14 10:30:00"})

    def w2_handler(request: httpx.Request) -> httpx.Response:
        w2_calls.append(request)
        return httpx.Response(200, json={"ok": True})

    writer = HaisReportWriter(
        base_url="https://hais.invalid", token="local-test", transport=httpx.MockTransport(w1_handler)
    )
    receipt_writer = EmrReceiptWriter(
        base_url="https://emr.invalid", token="local-test", transport=httpx.MockTransport(w2_handler)
    )
    payload = {
        "监测月份": "2025-03",
        "病例号": case_ref,
        "感染诊断": "手术切口感染",
        "判定依据": result["conclusion_draft"]["basis"][:2],
        "证据引用": [item["ref_id"] for item in result["evidence_refs"][:3]],
    }
    outcome = report_and_writeback(
        conn=conn,
        case_ref=case_ref,
        payload=payload,
        encounter_id=str(bundle["manifest"]["encounter_ref"]),
        case_type="手术切口感染",
        specimen_date="2025-03-10",
        confirmed=True,
        writer=writer,
        receipt_writer=receipt_writer,
    )
    traced = chain(conn, case_ref)
    state = str((traced.get("case") or {}).get("state") or "")
    receipt_nos = [item.get("receipt_no") for item in traced["timeline"] if item.get("receipt_no")]
    if not outcome["ok"] or outcome.get("receipt_no") != "R-LOOP-001":
        raise SystemExit(f"闭环失败：上报未成功 {outcome}")
    if state != "已回写" or len(w1_calls) != 1 or len(w2_calls) != 1:
        raise SystemExit(f"闭环失败：state={state}, W1={len(w1_calls)}, W2={len(w2_calls)}")
    if "R-LOOP-001" not in receipt_nos or traced["audit_count"] < 3:
        raise SystemExit(f"闭环失败：判定链不完整 {traced}")
    conn.close()

    report = {
        "case_ref": case_ref,
        "path": [
            "LIS 阳性结果", "证据包", "判定草稿", "人工确认",
            "HAIS 上报(W1)", "receipt_no", "EMR 回写(W2)", "台账反查判定链",
        ],
        "draft_status": result["conclusion_draft"]["status"],
        "evidence_ref_count": len(result["evidence_refs"]),
        "pending_item_count": len(result.get("pending_items") or []),
        "state": state,
        "receipt_no": outcome["receipt_no"],
        "idempotency_key": outcome["idempotency_key"],
        "w1_calls": len(w1_calls),
        "w2_calls": len(w2_calls),
        "audit_count": traced["audit_count"],
        "receipt_count": traced["receipt_count"],
    }
    target = PROJECT_ROOT / "reports" / "closed_loop_report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"[闭环] {case_ref}: {' → '.join(report['path'])}")
    print(f"[闭环] 状态={state} 回执号={outcome['receipt_no']} 审计={traced['audit_count']} 条")
    print(f"[闭环] 报告：{target.relative_to(PROJECT_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
