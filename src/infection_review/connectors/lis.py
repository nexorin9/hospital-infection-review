"""R1：检验系统 LIS 微生物阳性结果读客户端与轮询建队列。"""

from __future__ import annotations

from datetime import date
from typing import Any, Callable

from infection_review.connectors.base import BaseConnector

PATH = "/api/v1/clinical-results"
RESULT_FIELDS = (
    "specimen_no",
    "patient_ref",
    "encounter_id",
    "specimen_site",
    "organism",
    "specimen_date",
    "report_date",
)


class LisResultsAdapter(BaseConnector):
    system = "lis"

    def fetch_positive(self, since: str | date) -> dict[str, Any]:
        """GET ...?category=MICRO&organism_positive=true&from={yyyy-mm-dd}"""
        value = since.isoformat() if isinstance(since, date) else since
        payload = self.request(
            "GET",
            PATH,
            params={"category": "MICRO", "organism_positive": "true", "from": value},
        )
        rows = payload.get("results", []) if isinstance(payload, dict) else list(payload or [])
        return {"results": [dict(row) for row in rows]}


def poll_positive_results(
    adapter: LisResultsAdapter,
    *,
    since: str | date,
    on_result: Callable[[dict[str, Any]], Any] | None = None,
) -> list[dict[str, Any]]:
    """轮询一次：阳性结果逐条交给回调（默认入队回调由 pipeline/batch 提供）。"""
    rows = adapter.fetch_positive(since)["results"]
    for row in rows:
        if on_result is not None:
            on_result(row)
    return rows


def poll_and_enqueue(adapter: LisResultsAdapter, conn, *, since: str | date) -> list[str]:
    """定时轮询入口：阳性结果自动建判定任务入队，不依赖手工抄录。"""
    from infection_review.ledger import db

    def enqueue(row: dict[str, Any]) -> None:
        case_ref = str(row.get("case_ref") or row.get("specimen_no") or "<CASE_REF>")
        db.enqueue_case(
            conn,
            case_ref,
            dept=str(row.get("dept") or ""),
            trigger="LIS 微生物阳性轮询",
            payload=row,
        )

    return [str(row.get("case_ref") or row.get("specimen_no") or "<CASE_REF>") for row in poll_positive_results(adapter, since=since, on_result=enqueue)]
