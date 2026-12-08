"""MediVault AI FastAPI Application Entrypoint."""
from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .database import get_db, init_db, utcnow_iso
from .routers import admin, analytics_sharing, assistant, auth, dashboard, timeline_meds, vault
from .security import get_client_ip, hash_password, rate_limiter

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)


def bootstrap_admin_if_configured() -> None:
    if not config.ADMIN_BOOTSTRAP_EMAIL or not config.ADMIN_BOOTSTRAP_PASSWORD:
        return
    with get_db() as conn:
        exists = conn.execute(
            "SELECT id FROM users WHERE email = ?", (config.ADMIN_BOOTSTRAP_EMAIL.lower(),)
        ).fetchone()
        if not exists:
            uid = str(uuid.uuid4())
            now = utcnow_iso()
            conn.execute(
                """
                INSERT INTO users (id, email, password_hash, role, email_verified, is_active, created_at, updated_at)
                VALUES (?, ?, ?, 'admin', 1, 1, ?, ?)
                """,
                (uid, config.ADMIN_BOOTSTRAP_EMAIL.lower(), hash_password(config.ADMIN_BOOTSTRAP_PASSWORD), now, now),
            )
            conn.execute(
                "INSERT INTO user_profiles (user_id, full_name, updated_at) VALUES (?, 'Platform Admin', ?)",
                (uid, now),
            )


def create_app() -> FastAPI:
    init_db()
    bootstrap_admin_if_configured()

    app = FastAPI(
        title="MediVault AI API",
        version="1.0.0",
        description=(
            "Personal Digital Healthcare Management Platform with Secure Document Vault, "
            "OCR + AI Medical Document Analyzer, Consent-Gated RAG Health Assistant, "
            "Medicine Management, Health Analytics, and Expiring Doctor Sharing."
        ),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        if request.url.path.startswith("/api/"):
            ip = get_client_ip(request)
            if not rate_limiter.check(ip):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please wait a moment and try again."},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    app.include_router(auth.router)
    app.include_router(dashboard.router)
    app.include_router(vault.router)
    app.include_router(assistant.router)
    app.include_router(timeline_meds.router)
    app.include_router(analytics_sharing.router)
    app.include_router(admin.router)

    @app.get("/api/health", tags=["System"])
    def health_check() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": config.APP_NAME,
            "ai_mode": "gemini_live" if config.GEMINI_API_KEY else "demo_offline",
            "timestamp": utcnow_iso(),
        }

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @app.get("/", include_in_schema=False)
    @app.get("/share/{share_token}", include_in_schema=False)
    def serve_spa(share_token: str | None = None):
        index_file = STATIC_DIR / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return JSONResponse({"service": config.APP_NAME, "docs": "/docs"})

    return app


app = create_app()
