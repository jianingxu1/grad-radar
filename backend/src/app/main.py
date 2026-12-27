from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session, sessionmaker

from app.core.settings import get_settings
from app.jobs.router import create_router as create_jobs_router
from app.notifications.router import create_router as create_notifications_router
from app.sources.router import create_router as create_sources_router


def create_app(session_factory: sessionmaker[Session] | None = None) -> FastAPI:
    app = FastAPI(title="GradRadar", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "X-Telegram-Bot-Api-Secret-Token"],
    )

    @app.get("/", tags=["service"])
    def root() -> dict[str, str]:
        return {
            "name": "GradRadar API",
            "docs_url": "/docs",
            "health_url": "/health",
            "jobs_url": "/v1/jobs",
        }

    app.include_router(create_jobs_router(session_factory))
    app.include_router(create_sources_router(session_factory))
    app.include_router(create_notifications_router(session_factory))
    return app


app = create_app()
