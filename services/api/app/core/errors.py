"""Error handling: every error reaching a client is {code, message} with Arabic text."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.messages import MESSAGES, VALIDATION_MESSAGES, message

log = logging.getLogger("riwaq.errors")

_STATUS_CODES: dict[int, str] = {
    401: "SESSION_EXPIRED",
    403: "PERMISSION_DENIED",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    429: "TOO_MANY_REQUESTS",
}


class AppError(Exception):
    """Raise with a catalog code; never with free text."""

    def __init__(
        self,
        code: str,
        status_code: int = 400,
        extra: dict[str, Any] | None = None,
        **params: object,
    ) -> None:
        if code not in MESSAGES:
            raise ValueError(f"unknown message code: {code}")
        super().__init__(code)
        self.code = code
        self.status_code = status_code
        self.params = params
        self.extra = extra or {}


def _body(code: str, **params: object) -> dict[str, Any]:
    return {"code": code, "message": message(code, **params)}


def _translate(err: dict[str, Any]) -> str:
    kind = str(err.get("type", ""))
    ctx: dict[str, Any] = err.get("ctx") or {}
    if kind == "missing":
        return VALIDATION_MESSAGES["required"]
    if kind in ("phone", "email"):
        return VALIDATION_MESSAGES[kind]
    if kind == "string_too_long":
        return VALIDATION_MESSAGES["too_long"].format(max=ctx.get("max_length"))
    if kind == "string_too_short":
        return VALIDATION_MESSAGES["too_short"].format(min=ctx.get("min_length"))
    bound_keys = {
        "greater_than": ("gt", "min"),
        "greater_than_equal": ("ge", "min"),
        "less_than": ("lt", "max"),
        "less_than_equal": ("le", "max"),
    }
    if kind in bound_keys:
        ctx_key, name = bound_keys[kind]
        return VALIDATION_MESSAGES[kind].format(**{name: ctx.get(ctx_key)})
    return VALIDATION_MESSAGES["invalid"]


def _field_name(loc: tuple[Any, ...] | list[Any]) -> str:
    parts = [str(p) for p in loc if p not in ("body", "query", "path", "header", "cookie")]
    return ".".join(parts) or "_"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            {**_body(exc.code, **exc.params), **exc.extra}, status_code=exc.status_code
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = _STATUS_CODES.get(exc.status_code, "UNEXPECTED")
        params = {"minutes": 1} if code == "TOO_MANY_REQUESTS" else {}
        return JSONResponse(_body(code, **params), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for err in exc.errors():
            fields.setdefault(_field_name(err.get("loc", ())), _translate(err))
        body = _body("VALIDATION_ERROR")
        body["fields"] = fields
        return JSONResponse(body, status_code=422)

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error", exc_info=exc)
        return JSONResponse(_body("UNEXPECTED"), status_code=500)
