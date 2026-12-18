from contextlib import asynccontextmanager

import aioboto3
import httpx
from botocore.config import Config
from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.adapters.covers import OpenLibrary
from app.adapters.storage import S3Storage
from app.api.v1 import accounts, catalog, loans
from app.config import Settings
from app.database import Database
from app.http import handlers, trace
from app.schemas import ErrorResponse


@asynccontextmanager
async def lifespan(app):
    cfg = app.state.settings
    db = app.state.db = Database(cfg)
    try:
        await db.initialize(cfg)
        session = aioboto3.Session()
        async with (
            session.client(
                "s3",
                endpoint_url=cfg.s3_endpoint,
                region_name="us-east-1",
                aws_access_key_id=cfg.minio_root_user,
                aws_secret_access_key=cfg.minio_root_password.get_secret_value(),
                config=Config(
                    signature_version="s3v4",
                    s3={"addressing_style": "path"},
                    connect_timeout=3,
                    read_timeout=8,
                    retries={"max_attempts": 1},
                ),
            ) as client,
            httpx.AsyncClient(timeout=15) as http,
        ):
            app.state.storage = S3Storage(client, cfg.s3_bucket)
            await app.state.storage.ensure_bucket()
            app.state.covers = OpenLibrary(http)
            yield
    finally:
        await db.engine.dispose()


def create_app(settings: Settings | None = None):
    app = FastAPI(
        title="Библиотека · REST API",
        version="1.0.0",
        lifespan=lifespan,
        exception_handlers=handlers,
        description="Выполните POST /api/v1/auth/login. В Authorize вставьте только access_token. Для управления каталогом войдите как библиотекарь.",
    )
    cfg = app.state.settings = settings or Settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    app.middleware("http")(trace)
    api = APIRouter(
        prefix="/api/v1",
        responses={n: {"model": ErrorResponse} for n in (401, 403, 404, 409, 413, 422, 500, 502)},
    )
    for router in (accounts.auth, accounts.users, catalog.authors, catalog.books, loans.router):
        api.include_router(router)
    app.include_router(api)

    @app.get("/health", tags=["Система"], summary="Проверить запуск приложения")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return app
