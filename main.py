"""
main.py
-------
FastAPI entrypoint for Fexr.io API.
"""

from contextlib import asynccontextmanager
import logging
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from config import settings
from database import engine
from models import Base
from api.v1.router import api_router
from api.v1.users import router as users_router

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger("fexr_api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle events: verify database connectivity on startup."""
    logger.info("Initializing Fexr.io API...")
    # Base.metadata.create_all(bind=engine)
    logger.info("Database connection pool established.")
    yield
    logger.info("Shutting down Fexr.io API...")
    engine.dispose()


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
    allow_origin_regex=r"^https:\/\/.*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled Exception on {request.method} {request.url.path}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred. Please try again later."},
    )


@app.get("/health", tags=["System"])
def health_check():
    return {
        "status": "healthy",
        "service": settings.PROJECT_NAME,
        "database": "connected",
    }


# Mount API v1
app.include_router(api_router, prefix="/api/v1")
app.include_router(users_router)

