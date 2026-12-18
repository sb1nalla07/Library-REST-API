import logging
from time import perf_counter
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException

from app.errors import AppError
from app.schemas import ErrorInfo, ErrorResponse

log = logging.getLogger("uvicorn.error")


def error(request, status, code, message, field=None, details=None, headers=None):
    info = ErrorInfo(code=code, message=message, field=field, details=details or {})
    body = ErrorResponse(request_id=request.state.request_id, error=info)
    return JSONResponse(body.model_dump(), status_code=status, headers=headers)


async def app_error(request, exc: AppError):
    return error(
        request,
        exc.status,
        exc.code,
        str(exc),
        exc.field,
        exc.details,
        {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None,
    )


async def validation(request, exc: RequestValidationError):
    issues = [{"field": ".".join(map(str, e["loc"])), "type": e["type"]} for e in exc.errors()]
    return error(
        request,
        422,
        "VALIDATION_ERROR",
        "Проверьте параметры запроса",
        issues[0]["field"],
        {"issues": issues},
    )


async def http_error(request, exc: HTTPException):
    return error(request, exc.status_code, "HTTP_ERROR", str(exc.detail), headers=exc.headers)


async def integrity(request, exc: IntegrityError):
    if getattr(exc.orig, "sqlstate", None) == "23505":
        return error(
            request, 409, "DUPLICATE", "Запись с таким уникальным значением уже существует"
        )
    return error(request, 409, "RELATED_RECORDS", "Операция нарушает связи или ограничения таблиц")


handlers = {
    AppError: app_error,
    RequestValidationError: validation,
    HTTPException: http_error,
    IntegrityError: integrity,
}


async def trace(request: Request, call_next):
    request.state.request_id = rid = uuid4().hex
    start = perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        log.error("request_id=%s exception=%s", rid, type(exc).__name__)
        response = error(request, 500, "INTERNAL", "Внутренняя ошибка сервера")
    if request.method == "OPTIONS" and response.status_code == 400 and "origin" in request.headers:
        response = error(
            request,
            400,
            "CORS_REJECTED",
            "Источник, метод или заголовок не разрешён",
            headers={"Vary": "Origin"},
        )
    response.headers["X-Request-ID"] = rid
    route = getattr(request.scope.get("route"), "path", "unknown")
    log.info(
        "request_id=%s method=%s path=%s status=%s ms=%.1f",
        rid,
        request.method,
        route,
        response.status_code,
        (perf_counter() - start) * 1000,
    )
    return response
