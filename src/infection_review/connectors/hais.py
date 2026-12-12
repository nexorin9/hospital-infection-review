"""W1：院内监测系统 HAIS 出站上报与 W2：EMR 回写。

未经人工确认直接拒绝；W1 失败绝不触发 W2；同一幂等键重复提交只产生一条回执。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from infection_review.connectors.base import BaseConnector
from infection_review.errors import AppError, StateError
from infection_review.ledger import db
from infection_review.ledger.states import REPORTED, RETRY

REPORT_PATH = "/api/v1/infection-case-reports"
RECEIPT_PATH = "/api/v1/infection-case-reports"

#: WS/T 312—2009 附录 B 上报字段集（与 cards/registry.py 共用同一份顺序）
APPENDIX_B_FIELDS = (
    "监测月份",
    "住院号",
    "科室",
    "床号",
    "性别",
    "年龄",
    "入院日期",
    "出院日期",
    "住院天数",
    "疾病诊断",
    "疾病转归",
    "切口类型",
    "感染日期",
    "感染诊断",
    "感染与原发疾病关系",
    "危险因素及相关性",
    "培养标本名称",
    "送检日期",
    "病原体",
    "药敏结果",
)


def idempotency_key(encounter_id: str, case_type: str, specimen_date: str) -> str:
    raw = f"{encounter_id}|{case_type}|{specimen_date}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def payload_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


class HaisReportWriter(BaseConnector):
    system = "hais"

    def submit(self, payload: dict[str, Any], *, key: str) -> dict[str, Any]:
        """POST W1；幂等键在请求头上，重试沿用同一键。"""
        header = {"Idempotency-Key": key}
        response = self.request("POST", REPORT_PATH, json_body=payload, headers=header)
        if isinstance(response, dict):
            return response
        return {"receipt_no": "", "reported_at": ""}


class EmrReceiptWriter(BaseConnector):
    system = "emr"

    def write_receipt(self, receipt: dict[str, Any]) -> dict[str, Any]:
        """POST W2：仅在 W1 成功后调用。"""
        body = {
            "encounter_id": receipt.get("encounter_id", ""),
            "receipt_no": receipt.get("receipt_no", ""),
            "reported_at": receipt.get("reported_at", ""),
            "report_ref": receipt.get("report_ref", ""),
        }
        result = self.request("POST", RECEIPT_PATH, json_body=body)
        return result if isinstance(result, dict) else {"ok": True}


def report_and_writeback(
    *,
    conn,
    case_ref: str,
    payload: dict[str, Any],
    encounter_id: str,
    case_type: str,
    specimen_date: str,
    confirmed: bool,
    writer: HaisReportWriter,
    receipt_writer: EmrReceiptWriter | None = None,
) -> dict[str, Any]:
    """人工确认 → W1 → 回执落账 → W2；失败只落「上报失败待重试」。"""
    if not confirmed:
        raise StateError("未经院感科人工确认，发报函数拒绝调用")
    key = idempotency_key(encounter_id, case_type, specimen_date)
    digest = payload_hash(payload)
    try:
        result = writer.submit(payload, key=key)
    except AppError as exc:
        current = db.get_case(conn, case_ref)
        if current and current["state"] in {REPORTED, RETRY}:
            db.set_state_direct(conn, case_ref, RETRY)
        elif current:
            db.transition(conn, case_ref, RETRY)
        db.write_audit(conn, case_ref, "report", actor="hais", payload_hash=digest, receipt_no="")
        return {"ok": False, "error_code": exc.code, "idempotency_key": key, "message": str(exc)}
    receipt_no = str(result.get("receipt_no") or "")
    if not receipt_no:
        raise StateError("W1 成功但未返回 receipt_no，拒绝推进状态")
    db.insert_receipt(conn, case_ref, key, digest, receipt_no)
    current = db.get_case(conn, case_ref)
    if current and current["state"] not in {REPORTED, "已回写"}:
        db.transition(conn, case_ref, REPORTED)
    receipt = {
        "encounter_id": encounter_id,
        "receipt_no": receipt_no,
        "reported_at": result.get("reported_at") or datetime.now().astimezone().isoformat(timespec="seconds"),
        "report_ref": result.get("report_ref") or key,
    }
    writeback = None
    if receipt_writer is not None:
        try:
            writeback = receipt_writer.write_receipt(receipt)
        except AppError as exc:
            db.write_audit(conn, case_ref, "writeback", actor="emr", receipt_no=receipt_no, payload_hash=digest)
            return {
                "ok": True,
                "state": REPORTED,
                "receipt_no": receipt_no,
                "writeback_error": exc.code,
                "idempotency_key": key,
            }
    db.write_audit(conn, case_ref, "writeback", actor="emr", receipt_no=receipt_no, payload_hash=digest)
    current = db.get_case(conn, case_ref)
    if current and current["state"] == REPORTED:
        db.transition(conn, case_ref, "已回写")
    return {
        "ok": True,
        "receipt_no": receipt_no,
        "idempotency_key": key,
        "payload_hash": digest,
        "writeback": writeback,
    }
