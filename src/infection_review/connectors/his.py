"""R3：住院 HIS 医嘱读客户端。"""

from __future__ import annotations

from typing import Any

from infection_review.connectors.base import BaseConnector

ORDER_FIELDS = ("order_no", "order_type", "start_at", "stop_at")


class HisOrdersAdapter(BaseConnector):
    system = "his"

    def fetch_orders(self, encounter_id: str) -> dict[str, Any]:
        """GET /api/v1/encounters/{encounter_id}/orders"""
        path = f"/api/v1/encounters/{encounter_id}/orders"
        payload = self.request("GET", path)
        rows = payload.get("orders", []) if isinstance(payload, dict) else list(payload or [])
        return {"orders": [dict(row) for row in rows]}
