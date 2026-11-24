from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.routes import diagnosis, health, jobs, presets, projects, reference, restyles, shares
from common.errors import AppError
from common.settings import get_settings

app = FastAPI(
    title="de-tell API",
    version="0.1.0",
    description='오류 응답은 모두 `{"error": {"code", "message", "hint"}}` 형식입니다.',
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
def _app_error(_: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(exc.body(), status_code=exc.status)


@app.exception_handler(RequestValidationError)
def _validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
    err = AppError(
        422, "VALIDATION_ERROR", "요청 형식이 올바르지 않습니다.", details={"errors": exc.errors()}
    )
    return JSONResponse(jsonable_encoder(err.body()), status_code=422)


@app.exception_handler(StarletteHTTPException)
def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
    code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}.get(exc.status_code, "HTTP_ERROR")
    return JSONResponse(AppError(exc.status_code, code, str(exc.detail)).body(), status_code=exc.status_code)


app.include_router(health.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(presets.router, prefix="/api")
app.include_router(restyles.router, prefix="/api")
app.include_router(diagnosis.router, prefix="/api")
app.include_router(reference.router, prefix="/api")
app.include_router(shares.router, prefix="/api")
