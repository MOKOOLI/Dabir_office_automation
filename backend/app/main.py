from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.auth import router as auth_router
from app.api.correspondence import router as correspondence_router
from app.api.invitations import router as invitations_router
from app.core.config import get_settings
from app.db import engine


def create_app(database_engine=None) -> FastAPI:
    settings = get_settings()
    active_engine = database_engine or engine
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="رابط برنامه‌نویسی سامانه اتوماسیون اداری دبیر",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    application.include_router(auth_router, prefix=settings.api_v1_prefix)
    application.include_router(invitations_router, prefix=settings.api_v1_prefix)
    application.include_router(correspondence_router, prefix=settings.api_v1_prefix)

    @application.get("/api/v1/health", tags=["سلامت"], summary="بررسی زنده بودن سرویس")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "dabir-api"}

    @application.get("/api/v1/ready", tags=["سلامت"], summary="بررسی آماده‌به‌کار بودن سرویس")
    def readiness() -> dict[str, str]:
        try:
            with active_engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Database is not ready") from exc
        return {"status": "ready", "database": "connected"}

    return application


app = create_app()
