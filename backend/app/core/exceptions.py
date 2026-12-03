"""Clean, consistent error responses for the API.

All errors use the envelope::

    {
        "error": {
            "code": "not_found",
            "message": "Project not found",
            "details": null
        }
    }
"""

from __future__ import annotations

import logging
import uuid
from typing import Any, Dict, Optional

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings
from app.core.structured_logging import redact_sensitive

logger = logging.getLogger("tobi_shorts_studio.errors")


def _get_request_id(request: Request) -> str:
    req_id = getattr(request.state, "request_id", None) or request.headers.get("X-Request-ID")
    return str(req_id) if req_id else uuid.uuid4().hex[:12]


def _is_dev_mode() -> bool:
    return bool(settings.debug or settings.app_env.lower() == "development")


class AppError(HTTPException):
    def __init__(
        self,
        status_code: int,
        message: str,
        code: Optional[str] = None,
        headers: Optional[Dict[str, Any]] = None,
        details: Optional[Any] = None,
    ) -> None:
        detail: Dict[str, Any] = {"error": {"code": code or "error", "message": message}}
        if details is not None:
            detail["error"]["details"] = details
        super().__init__(status_code=status_code, detail=detail, headers=headers)


def not_found(message: str = "Resource not found") -> AppError:
    return AppError(status.HTTP_404_NOT_FOUND, message, code="not_found")


def validation_error(message: str) -> AppError:
    return AppError(status.HTTP_400_BAD_REQUEST, message, code="validation_error")


def conflict(message: str) -> AppError:
    return AppError(status.HTTP_409_CONFLICT, message, code="conflict")


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content=exc.detail)


async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    errors = [
        {"field": ".".join(str(part) for part in err.get("loc", [])), "message": err.get("msg")}
        for err in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "error": {
                "code": "validation_error",
                "message": "Request validation failed",
                "details": errors,
            }
        },
    )


async def sqlalchemy_error_handler(request: Request, exc: SQLAlchemyError) -> JSONResponse:
    req_id = _get_request_id(request)
    logger.exception(
        "Unhandled database error (%s) on %s %s [request_id=%s]",
        type(exc).__name__,
        request.method,
        request.url.path,
        req_id,
        extra={
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
        },
    )
    error_body: Dict[str, Any] = {
        "code": "database_error",
        "message": "A database error occurred",
        "request_id": req_id,
    }
    if _is_dev_mode():
        error_body["exception_type"] = type(exc).__name__
        error_body["detail"] = redact_sensitive(str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": error_body},
        headers={"X-Request-ID": req_id},
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    req_id = _get_request_id(request)
    logger.exception(
        "Unhandled exception (%s) on %s %s [request_id=%s]",
        type(exc).__name__,
        request.method,
        request.url.path,
        req_id,
        extra={
            "request_id": req_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
        },
    )
    error_body: Dict[str, Any] = {
        "code": "internal_error",
        "message": "An unexpected error occurred",
        "request_id": req_id,
    }
    if _is_dev_mode():
        error_body["exception_type"] = type(exc).__name__
        error_body["detail"] = redact_sensitive(str(exc))
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": error_body},
        headers={"X-Request-ID": req_id},
    )
