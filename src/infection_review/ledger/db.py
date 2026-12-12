"""SQLite 台账：case / audit / report_receipt 三表与事务化状态迁移。"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from infection_review.ledger.states import CANDIDATE, require_transition

DEFAULT_DB_PATH = "data/ledger.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS "case" (
    case_ref TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    dept TEXT,
    trigger TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    payload_hash TEXT
);
CREATE INDEX IF NOT EXISTS idx_case_state ON "case"(state);
CREATE INDEX IF NOT EXISTS idx_case_updated ON "case"(updated_at);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_ref TEXT NOT NULL,
    stage TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    model TEXT,
    prompt_hash TEXT,
    schema_version TEXT,
    latency_ms INTEGER,
    usage TEXT,
    payload_hash TEXT,
    receipt_no TEXT,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_case ON audit(case_ref, at);
CREATE TABLE IF NOT EXISTS report_receipt (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_ref TEXT NOT NULL,
    idempotency_key TEXT NOT NULL UNIQUE,
    payload_hash TEXT NOT NULL,
    receipt_no TEXT NOT NULL,
    reported_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_receipt_case ON report_receipt(case_ref, reported_at);
"""


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def connect(path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    database = Path(path)
    database.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(database, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def enqueue_case(conn: sqlite3.Connection, case_ref: str, *, dept: str = "", trigger: str = "", payload: dict | None = None) -> None:
    """阳性结果入队；重复入队不覆盖已有状态。"""
    payload_hash = _hash_payload(payload or {})
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO \"case\"(case_ref,state,dept,trigger,created_at,updated_at,payload_hash) VALUES(?,?,?,?,?,?,?)",
            (case_ref, CANDIDATE, dept, trigger, _now(), _now(), payload_hash),
        )


def _hash_payload(payload: dict) -> str:
    import hashlib

    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def get_case(conn: sqlite3.Connection, case_ref: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM \"case\" WHERE case_ref=?", (case_ref,)).fetchone()
    return dict(row) if row else None


def transition(conn: sqlite3.Connection, case_ref: str, target: str) -> None:
    """先校验迁移合法性再更新；非法迁移不改数据。"""
    current = get_case(conn, case_ref)
    if current is None:
        raise KeyError(f"台账无此病例：{case_ref}")
    require_transition(current["state"], target)
    with conn:
        conn.execute(
            "UPDATE \"case\" SET state=?, updated_at=? WHERE case_ref=?",
            (target, _now(), case_ref),
        )


def set_state_direct(conn: sqlite3.Connection, case_ref: str, state: str) -> None:
    """仅用于初始化/修复；“推进业务状态”必须走 transition。"""
    with conn:
        conn.execute("UPDATE \"case\" SET state=?, updated_at=? WHERE case_ref=?", (state, _now(), case_ref))


def write_audit(
    conn: sqlite3.Connection,
    case_ref: str,
    stage: str,
    *,
    actor: str = "",
    model: str | None = None,
    prompt_hash: str | None = None,
    schema_version: str | None = None,
    latency_ms: int | None = None,
    usage: dict | None = None,
    payload_hash: str | None = None,
    receipt_no: str | None = None,
) -> int:
    with conn:
        cursor = conn.execute(
            "INSERT INTO audit(case_ref,stage,actor,model,prompt_hash,schema_version,latency_ms,usage,payload_hash,receipt_no,at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (
                case_ref,
                stage,
                actor,
                model,
                prompt_hash,
                schema_version,
                latency_ms,
                json.dumps(usage or {}, ensure_ascii=False, sort_keys=True),
                payload_hash,
                receipt_no,
                _now(),
            ),
        )
    return int(cursor.lastrowid)


def insert_receipt(
    conn: sqlite3.Connection,
    case_ref: str,
    idempotency_key: str,
    payload_hash: str,
    receipt_no: str,
) -> bool:
    """同幂等键重复提交只落一条；返回是否新增。"""
    with conn:
        cursor = conn.execute(
            "INSERT OR IGNORE INTO report_receipt(case_ref,idempotency_key,payload_hash,receipt_no,reported_at) VALUES(?,?,?,?,?)",
            (case_ref, idempotency_key, payload_hash, receipt_no, _now()),
        )
    return cursor.rowcount > 0


def list_cases(
    conn: sqlite3.Connection,
    *,
    state: str | None = None,
    dept: str | None = None,
    since: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if state:
        clauses.append("state=?")
        args.append(state)
    if dept:
        clauses.append("dept=?")
        args.append(dept)
    if since:
        clauses.append("updated_at>=?")
        args.append(since)
    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    rows = conn.execute(
        f"SELECT * FROM \"case\"{where} ORDER BY updated_at DESC LIMIT ?", (*args, limit)
    ).fetchall()
    return [dict(row) for row in rows]


def query_chain(conn: sqlite3.Connection, case_ref: str) -> dict[str, Any]:
    """按病例号反查完整判定链：台账、审计、回执，按时间序。"""
    case = get_case(conn, case_ref)
    if case is None:
        raise KeyError(f"台账无此病例：{case_ref}")
    audits = [dict(row) for row in conn.execute("SELECT * FROM audit WHERE case_ref=? ORDER BY at,id", (case_ref,))]
    receipts = [
        dict(row) for row in conn.execute("SELECT * FROM report_receipt WHERE case_ref=? ORDER BY reported_at,id", (case_ref,))
    ]
    return {"case": case, "audit": audits, "receipts": receipts}


def export_ledger_csv(conn: sqlite3.Connection, path: str | Path) -> Path:
    """导出病例台账 CSV（只含脱敏主键与状态，不写姓名/住院号）。"""
    import csv

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    rows = list_cases(conn, limit=100000)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["case_ref", "state", "dept", "trigger", "created_at", "updated_at", "payload_hash"])
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in writer.fieldnames})
    return target
