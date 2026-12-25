from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import redis
from sqlalchemy import text

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.middleware.rate_limit import RateLimitMiddleware
from app.middleware.security_headers import SecurityHeadersMiddleware
from app.routers import alerts, auth, devices, history, ingestion, intelligence, recipients, ws
from app.routers.privacy_rights import (
    consents as pr_consents,
    organisations as pr_orgs,
    requests as pr_requests,
)
from app.intelligence.recipient_intelligence import seed_and_link_recipient_organisations
from app.schemas.common import HealthResponse
from app.services.privacy_rights.org_catalog_seed import enrich_organisation_rights_urls
from app.services.tracker_seed import seed_tracker_intelligence

settings = get_settings()
logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger("privacytrace.api")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Seed curated tracker intelligence idempotently if tables exist
    try:
        db = SessionLocal()
        try:
            added = seed_tracker_intelligence(db, settings.tracker_seed_path)
            if added:
                logger.info("Seeded %d tracker intelligence entries.", added)
            orgs_added = seed_and_link_recipient_organisations(db)
            if orgs_added:
                logger.info("Seeded %d recipient organisations.", orgs_added)
            enriched = enrich_organisation_rights_urls(db)
            if enriched:
                logger.info("Enriched %d organisations with official rights URLs.", enriched)
        finally:
            db.close()
    except Exception as exc:
        logger.warning("Skipping tracker seed on startup: %s", type(exc).__name__)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="PRIVACYTRACE API",
        version="0.3.0",
        description=(
            "Intelligent Personal Data Tracking & Privacy Protection Platform API. "
            "Receives privacy-minimized Chrome MV3 telemetry, independently validates "
            "tracker intelligence & evidence tiers, computes explainable risk assessments, "
            "and manages real-time alerts."
        ),
        lifespan=lifespan,
    )

    # Middleware
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Device-Token"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        # Never expose stack traces or sensitive values to clients
        logger.error("Unhandled exception: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An internal error occurred."},
        )

    @app.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check():
        db_status = "ok"
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"

        redis_status = "ok"
        try:
            r = redis.from_url(settings.redis_url, socket_timeout=0.5)
            r.ping()
        except Exception:
            redis_status = "error"

        overall = "ok" if db_status == "ok" and redis_status == "ok" else "degraded"
        return HealthResponse(status=overall, database=db_status, redis=redis_status, version="0.3.0")

    prefix = settings.api_v1_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(devices.router, prefix=prefix)
    app.include_router(ingestion.router, prefix=prefix)
    app.include_router(history.router, prefix=prefix)
    app.include_router(alerts.router, prefix=prefix)
    app.include_router(intelligence.router, prefix=prefix)
    app.include_router(recipients.router, prefix=prefix)
    # Phase 7 Privacy Rights & Data Removal Centre mounted on /api per contract
    app.include_router(pr_orgs.router, prefix="/api")
    app.include_router(pr_consents.router, prefix="/api")
    app.include_router(pr_requests.router, prefix="/api")
    app.include_router(ws.router)

    return app


app = create_app()
