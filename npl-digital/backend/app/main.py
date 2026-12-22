"""FastAPI application entrypoint for NPL Digital."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.api.ws.live_score import router as ws_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.APP_NAME,
        description="Nepal Premier League (NPL) Digital Platform — REST & Live Scoring API",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

    register_exception_handlers(application)
    application.include_router(api_v1_router, prefix=settings.API_V1_PREFIX)
    application.include_router(ws_router)

    @application.get("/", tags=["System"])
    def root() -> dict[str, str]:
        return {
            "app": settings.APP_NAME,
            "status": "running",
            "docs": "/docs",
            "health": f"{settings.API_V1_PREFIX}/health",
            "frontend": "http://localhost:5173",
        }

    return application


app = create_app()
