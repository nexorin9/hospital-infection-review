"""按病例号反查完整判定链与台账过滤导出。"""

from __future__ import annotations

import json
from typing import Any

from infection_review.ledger import db
from infection_review.ledger.audit import record_audit  # noqa: F401  统一入口


def chain(conn, case_ref: str) -> dict[str, Any]:
    """一次返回证据来源、模型调用、规则包版本、报文哈希与回执号（时间序）。"""
    result = db.query_chain(conn, case_ref)
    timeline: list[dict[str, Any]] = []
    for row in result["audit"]:
        timeline.append(
            {
                "at": row["at"],
                "kind": "audit",
                "stage": row["stage"],
                "actor": row["actor"],
                "model": row["model"],
                "prompt_hash": row["prompt_hash"],
                "schema_version": row["schema_version"],
                "latency_ms": row["latency_ms"],
                "usage": json.loads(row["usage"] or "{}") if isinstance(row["usage"], str) else row["usage"],
                "payload_hash": row["payload_hash"],
                "receipt_no": row["receipt_no"],
            }
        )
    for row in result["receipts"]:
        timeline.append(
            {
                "at": row["reported_at"],
                "kind": "receipt",
                "idempotency_key": row["idempotency_key"],
                "payload_hash": row["payload_hash"],
                "receipt_no": row["receipt_no"],
            }
        )
    timeline.sort(key=lambda item: item["at"])
    return {"case": result["case"], "timeline": timeline, "audit_count": len(result["audit"]), "receipt_count": len(result["receipts"])}
