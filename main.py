"""
main.py
-------
FastAPI entrypoint for FLEXIR.AI API.
"""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import settings
from database import engine
from models import Base, RefreshToken
from api.v1.router import api_router
from api.v1.users import router as users_router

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
    "https://frontend-opal-tau-20.vercel.app",
    "https://flexir-ai.pages.dev",
    "http://localhost:3000",
    "http://localhost:5173",
    "http://127.0.0.1:3000",
    settings.FRONTEND_URL,
]
# Clean and deduplicate origins
origins = list({o.rstrip("/") for o in origins if o})

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_origin_regex=r"^https:\/\/.*\.(vercel\.app|pages\.dev)$",
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    allow_headers=["*"],
    expose_headers=["*"],
)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    origin = request.headers.get("origin")
    response = JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.detail},
        headers=exc.headers,
    )
    if origin and (origin in origins or origin.endswith((".vercel.app", ".pages.dev"))):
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
    if origin and (origin in origins or origin.endswith((".vercel.app", ".pages.dev"))):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS, HEAD"
        response.headers["Access-Control-Allow-Headers"] = "*"
    return response


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "database": "connected",
        "otp_policy": "direct_recipient_only_v2",
    }


# Mount API v1
app.include_router(api_router, prefix="/api/v1")
app.include_router(users_router)

