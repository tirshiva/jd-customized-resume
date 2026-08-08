from contextlib import asynccontextmanager
import asyncio
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.db.init_db import init_db
from app.db.session import engine
from app.api.v1.router import router as api_router
from app.logging import bind_log_context, clear_log_context, configure_logging, logger


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)
    logger.info("app_starting", app_env=settings.app_env)
    settings.latex_input_dir.mkdir(parents=True, exist_ok=True)
    settings.latex_output_dir.mkdir(parents=True, exist_ok=True)
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    db_initialized = False
    for attempt in range(1, 6):
        try:
            await init_db(engine)
            db_initialized = True
            break
        except Exception as exc:
            logger.warning("db_init_retry", attempt=attempt, error=str(exc))
            await asyncio.sleep(1.5)

    if not db_initialized:
        from app.db.mode import enable_memory_mode

        logger.warning("db_init_failed_switching_to_memory_mode")
        enable_memory_mode()
    yield
    logger.info("app_stopping")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(log_level=settings.log_level, app_env=settings.app_env)
    app = FastAPI(
        title="Resume AI",
        description="Agentic resume customization",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_logging_middleware(request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid4())
        client_ip = request.client.host if request.client else "unknown"
        clear_log_context()
        bind_log_context(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            client_ip=client_ip,
        )
        started_at = perf_counter()
        logger.info("request_started")

        try:
            response = await call_next(request)
        except Exception:
            duration_ms = round((perf_counter() - started_at) * 1000, 2)
            logger.exception("request_failed", duration_ms=duration_ms)
            clear_log_context()
            raise

        duration_ms = round((perf_counter() - started_at) * 1000, 2)
        response.headers["x-request-id"] = request_id
        logger.info("request_completed", status_code=response.status_code, duration_ms=duration_ms)
        clear_log_context()
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        logger.warning(
            "request_validation_failed",
            path=request.url.path,
            errors=exc.errors(),
        )
        return JSONResponse(
            status_code=422,
            content={"detail": exc.errors()},
        )

    app.include_router(api_router, prefix="/api/v1")
    return app


app = create_app()
