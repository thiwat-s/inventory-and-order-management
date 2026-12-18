from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


async def http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={"error": {"code": exc.status_code, "message": exc.detail}})


async def validation_error(request: Request, exc: RequestValidationError):
    details = [{"field": ".".join(str(part) for part in issue["loc"] if part != "body"), "message": issue["msg"]} for issue in exc.errors()]
    return JSONResponse(status_code=422, content={"error": {"code": 422, "message": "Request validation failed", "details": details}})
