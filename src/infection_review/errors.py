"""固定错误码与业务异常。

错误码表由 spec.md §6 / task 39 固定，任何模块不得自造同义码。
失败一律带上下文，禁止静默改数据。
"""

from __future__ import annotations


TIMEOUT = "TIMEOUT"
UNAUTHORIZED = "UNAUTHORIZED"
NOT_FOUND = "NOT_FOUND"
SERVER_ERROR = "SERVER_ERROR"
SCHEMA_INVALID = "SCHEMA_INVALID"
STATE_INVALID = "STATE_INVALID"
MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
UPSTREAM_MISSING = "UPSTREAM_MISSING"

ALL_ERROR_CODES = (
    TIMEOUT,
    UNAUTHORIZED,
    NOT_FOUND,
    SERVER_ERROR,
    SCHEMA_INVALID,
    STATE_INVALID,
    MODEL_UNAVAILABLE,
    UPSTREAM_MISSING,
)


class AppError(RuntimeError):
    """带固定错误码的异常。"""

    code = SCHEMA_INVALID

    def __init__(self, message: str, *, code: str | None = None, context: dict | None = None):
        super().__init__(message)
        if code is not None:
            self.code = code
        self.context = dict(context or {})

    def as_dict(self) -> dict:
        return {"error_code": self.code, "message": str(self), "context": dict(self.context)}


class TimeoutErrorApp(AppError):
    code = TIMEOUT


class UnauthorizedError(AppError):
    code = UNAUTHORIZED


class NotFoundError(AppError):
    code = NOT_FOUND


class ServerError(AppError):
    code = SERVER_ERROR


class UpstreamMissingError(AppError):
    code = UPSTREAM_MISSING


class SchemaError(AppError):
    code = SCHEMA_INVALID


class StateError(AppError):
    code = STATE_INVALID


class ModelUnavailableError(AppError):
    code = MODEL_UNAVAILABLE
