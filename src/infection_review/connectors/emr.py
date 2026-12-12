"""R2：电子病历 EMR 文档读客户端。"""

from __future__ import annotations

from typing import Any

from infection_review.connectors.base import BaseConnector

DOCUMENT_FIELDS = ("document_id", "doc_type", "authored_at", "body_text", "section")


class EmrDocumentsAdapter(BaseConnector):
    system = "emr"

    def fetch_documents(self, encounter_id: str) -> dict[str, Any]:
        """GET /api/v1/encounters/{encounter_id}/documents"""
        path = f"/api/v1/encounters/{encounter_id}/documents"
        payload = self.request("GET", path)
        rows = payload.get("documents", []) if isinstance(payload, dict) else list(payload or [])
        return {"documents": [dict(row) for row in rows]}
