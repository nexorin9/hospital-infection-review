"""R4：手麻系统手术记录读客户端。"""

from __future__ import annotations

from typing import Any

from infection_review.connectors.base import BaseConnector

RECORD_FIELDS = ("operation_no", "operation_date", "incision_type", "endoscope_used", "asa_score", "surgeon_code")


class OrRecordAdapter(BaseConnector):
    system = "or"

    def fetch_record(self, operation_no: str) -> dict[str, Any]:
        """GET /api/v1/operations/{operation_no}/record"""
        path = f"/api/v1/operations/{operation_no}/record"
        payload = self.request("GET", path)
        record = payload.get("record", payload) if isinstance(payload, dict) else {}
        return {"record": dict(record or {})}
