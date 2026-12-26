"""
main.py
-------
FastAPI entrypoint for FLEXIR.AI API.
"""

from contextlib import asynccontextmanager
import logging
import re
import time
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import settings
import asyncio
from sqlalchemy import text
from database import engine
from models import Base, RefreshToken
from api.v1.router import api_router
from services.system_monitor import record_http_request

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("fexr_api")

DEFAULT_DEV_SECRET = "super_secret_jwt_key_for_fexr_co_pilot_2026"
if settings.SECRET_KEY == DEFAULT_DEV_SECRET:
    logger.warning(
        "SECURITY WARNING: SECRET_KEY is set to the default development secret string! "
        "In production, configure a unique cryptographic SECRET_KEY in your environment variables."
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle events: verify database connectivity on startup."""
    logger.info("Initializing FLEXIR.AI API...")
    if settings.SECRET_KEY == DEFAULT_DEV_SECRET:
        logger.warning(
            "SECURITY WARNING: Server started with default development SECRET_KEY. "
            "Set a strong SECRET_KEY in production!"
        )
    import database
    try:
        Base.metadata.create_all(bind=database.engine)
        logger.info("Database schema synchronized (refresh_tokens ensured) and pool established.")
    except Exception as e:
        logger.warning(f"Database schema initialization deferred: {e}")
    yield
    logger.info("Shutting down FLEXIR.AI API...")
    try:
        database.engine.dispose()
    except Exception:
        pass


app = FastAPI(
    title=settings.PROJECT_NAME,
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS Configuration
origins = [
    "https://flexir-ai.pages.dev",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    settings.FRONTEND_URL,
]
# Clean and deduplicate origins
origins = list({o.rstrip("/") for o in origins if o})
_ALLOWED_ORIGIN_REGEX = re.compile(r"^https:\/\/([a-z0-9-]+\.)?flexir-ai\.pages\.dev$", re.IGNORECASE)


def _is_allowed_origin(origin: str | None) -> bool:
    if not origin:
        return False
    clean = origin.rstrip("/")
    return clean in origins or bool(_ALLOWED_ORIGIN_REGEX.match(clean))


app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"^https:\/\/([a-z0-9-]+\.)?flexir-ai\.pages\.dev$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["*"],
    expose_headers=["*"],
)


@app.middleware("http")
async def system_monitor_middleware(request: Request, call_next):
    """Capture anomalous HTTP traffic for the Admin System Health monitor."""
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - started) * 1000.0
        route_obj = request.scope.get("route")
        route_path = getattr(route_obj, "path", None) or request.url.path
        record_http_request(
            route_path,
            request.method,
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            elapsed_ms,
            error_detail=f"{type(exc).__name__}: {exc}",
            error_kind="unhandled_exception",
        )
        raise
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    route_obj = request.scope.get("route")
    route_path = getattr(route_obj, "path", None) or request.url.path
    record_http_request(route_path, request.method, response.status_code, elapsed_ms)
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    origin = request.headers.get("origin")
    response = JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )
    if _is_allowed_origin(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        response.headers["Access-Control-Allow-Headers"] = "*"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled Exception on {request.method} {request.url.path}: {exc}", exc_info=True)
    origin = request.headers.get("origin")
    response = JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred. Please try again later."},
    )
    if _is_allowed_origin(origin):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        response.headers["Access-Control-Allow-Headers"] = "*"
    return response


def _probe_database():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()


@app.get("/ready", tags=["System"])
async def readiness():
    from fastapi import HTTPException

    try:
        await asyncio.wait_for(asyncio.to_thread(_probe_database), timeout=3)
    except Exception:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ready", "database": "connected"}


@app.get("/health", tags=["System"])
def health_check():
    """Liveness probe plus boolean integration-readiness flags (zero secrets)."""
    from services.enrichment_pipeline import get_connector_status

    connectors = get_connector_status()
    gemini_key = (settings.GEMINI_API_KEY or "").strip()
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "database": "unchecked",
        "otp_policy": "direct_recipient_only_v2",
        "connectors": {
            "gemini": bool(gemini_key) and not gemini_key.startswith(("AIzaSy_mock", "test_", "AIzaSyFake")),
            "stripe": bool((settings.STRIPE_SECRET_KEY or "").strip()) and not (settings.STRIPE_SECRET_KEY or "").startswith("sk_test_mock"),
            "tap": bool((settings.TAP_API_KEY or "").strip()) and not (settings.TAP_API_KEY or "").startswith("sk_test_mock"),
            "paddle": bool((settings.PADDLE_API_KEY or "").strip()) and not (settings.PADDLE_API_KEY or "").startswith("pdl_mock"),
            "dodo": bool((settings.DODO_API_KEY or "").strip()) and not (settings.DODO_API_KEY or "").startswith(("dodo_mock", "mock_")),
            "gmail_smtp": connectors.get("gmail_smtp", False),
            "jsearch_jobs": connectors.get("jsearch_jobs", False),
            "apollo_people": connectors.get("apollo_people", False),
            "hunter_email": connectors.get("hunter_email_finder_and_verifier", False),
            "apify": connectors.get("apify_linkedin_and_jobs", False),
            "resend_email": connectors.get("resend_email", False),
        },
    }


# Mount API v1 (user endpoints live ONLY under /api/v1/users/...)
app.include_router(api_router, prefix="/api/v1")

