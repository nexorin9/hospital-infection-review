"""模型业务调用、审计元数据落库与不可达降级。

降级硬约束：不生成结论、不推进状态、不写回、不上报；只给确定性兜底清单。
"""

from __future__ import annotations

from typing import Any, Callable

from infection_review.errors import AppError
from infection_review.ledger import db
from infection_review.model.gateway import GatewayResponse, ModelGateway
from infection_review.model.prompts import prompt_hash
from infection_review.model.schemas import SCHEMA_VERSION


def call_model_task(
    *,
    gateway: ModelGateway,
    conn,
    case_ref: str,
    stage: str,
    prompt: str,
    allowed_sites: set[str] | None = None,
    evidence_checklist: list[str] | None = None,
    window_results: dict[str, Any] | None = None,
    manual_items: list[str] | None = None,
) -> dict[str, Any]:
    """调网关并把元数据写审计表；失败转「待人工判定」且业务状态原样保留。"""
    try:
        result: GatewayResponse = gateway.call(stage, prompt, allowed_sites=allowed_sites)
    except AppError as exc:
        db.write_audit(
            conn,
            case_ref,
            "model",
            actor="model-gateway",
            model=getattr(gateway, "model", ""),
            prompt_hash=prompt_hash(stage),
            schema_version=SCHEMA_VERSION,
            latency_ms=None,
            usage={"error_code": exc.code},
        )
        return deterministic_fallback(
            reason=str(exc),
            error_code=exc.code,
            evidence_checklist=evidence_checklist,
            window_results=window_results,
            manual_items=manual_items,
        )
    db.write_audit(
        conn,
        case_ref,
        "model",
        actor="model-gateway",
        model=result.meta["model"],
        prompt_hash=result.meta["prompt_hash"],
        schema_version=result.meta["schema_version"],
        latency_ms=result.meta["latency_ms"],
        usage=result.meta["usage"],
    )
    return {"status": "模型草稿", "payload": result.payload, "meta": result.meta}


def deterministic_fallback(
    *,
    reason: str,
    error_code: str,
    evidence_checklist: list[str] | None = None,
    window_results: dict[str, Any] | None = None,
    manual_items: list[str] | None = None,
) -> dict[str, Any]:
    """确定性兜底：清单 + 时间窗结果 + 待人工要素，绝无结论。"""
    return {
        "status": "待人工判定",
        "conclusion": None,
        "reason": reason,
        "error_code": error_code,
        "evidence_checklist": list(evidence_checklist or []),
        "window_results": dict(window_results or {}),
        "manual_items": list(
            manual_items
            or [
                "感染灶部位与首现日期（须回指病程原文）",
                "48 h / 14 d 时间窗结论复核",
                "标本部位与感染部位一致性",
            ]
        ),
        "side_effects": {"state_advanced": False, "written_back": False, "reported": False},
    }
