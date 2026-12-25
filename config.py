import os
"""
config.py
---------
Centralized configuration using Pydantic Settings.
Loads from environment variables or .env file.
"""

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Placeholder SECRET_KEY values that must never protect a production deployment.
_INSECURE_SECRET_MARKERS = frozenset(
    {
        "",
        "super_secret_jwt_key_for_fexr_co_pilot_2026",
        "changeme",
        "change_me",
        "secret",
        "test",
    }
)


class Settings(BaseSettings):
    # App
    PROJECT_NAME: str = "FLEXIR.AI API"
    API_URL: str = "https://fexr-io.onrender.com"
    FRONTEND_URL: str = "https://flexir-ai.pages.dev"

    # Database
    DATABASE_URL: str = "postgresql+psycopg2://fexr_user:fexr_password@db:5432/fexr_db"
    REDIS_URL: str = "redis://redis:6379/0"

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def normalize_database_url(cls, v: str) -> str:
        if isinstance(v, str):
            if v.startswith("postgres://"):
                return v.replace("postgres://", "postgresql+psycopg2://", 1)
            if v.startswith("postgresql://") and not v.startswith("postgresql+"):
                return v.replace("postgresql://", "postgresql+psycopg2://", 1)
        return v

    @model_validator(mode="after")
    def enforce_production_secret_key(self) -> "Settings":
        """
        Refuses to instantiate with an empty or placeholder SECRET_KEY when the
        environment is explicitly production. JWTs signed with a known default
        would be forgeable, so production must fail fast instead of booting.
        """
        env = (self.ENVIRONMENT or "").strip().lower()
        if env in {"production", "prod"}:
            secret_value = (self.SECRET_KEY or "").strip()
            if not secret_value or secret_value.lower() in _INSECURE_SECRET_MARKERS:
                raise ValueError(
                    "SECRET_KEY must be set to a strong unique value in production. "
                    "Configure the SECRET_KEY environment variable before deploying."
                )
        return self

    # Auth
    SECRET_KEY: str = Field(default="super_secret_jwt_key_for_fexr_co_pilot_2026", description="Cryptographic secret key for signing JWT tokens")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60  # Short-lived access token (60 minutes)
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30  # Persistent refresh token (30 days)
    ADMIN_EMAIL: str = "chefanshid@gmail.com"
    GOOGLE_CLIENT_ID: str = ""
    OTP_COOLDOWN_SECONDS: int = 60
    OTP_MAX_PER_WINDOW: int = 5
    OTP_WINDOW_MINUTES: int = 15

    # Email Delivery
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = ""
    SENDGRID_API_KEY: str = ""
    SENDGRID_FROM_EMAIL: str = ""
    MAILGUN_API_KEY: str = ""
    MAILGUN_DOMAIN: str = ""
    SMTP_HOST: str = "smtp.gmail.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_APP_PASSWORD: str = ""
    ENVIRONMENT: str = "development"

    @property
    def production_billing(self) -> bool:
        return self.ENVIRONMENT.strip().lower() in {"production", "prod"}

    # Payments
    # No mock keys are hardcoded: live vs sandbox mode is driven strictly by env vars.
    # Empty values keep each gateway in explicit mock/sandbox mode.
    STRIPE_SECRET_KEY: str = ""
    STRIPE_WEBHOOK_SECRET: str = ""
    TAP_API_KEY: str = ""
    TAP_WEBHOOK_SECRET: str = ""
    PADDLE_API_KEY: str = ""
    PADDLE_WEBHOOK_SECRET: str = ""
    PADDLE_ENVIRONMENT: str = "sandbox"
    PADDLE_PRICE_SINGLE: str = ""
    PADDLE_PRICE_BUNDLE: str = ""
    PADDLE_PRICE_ADDON_MANAGER: str = ""
    PADDLE_PRICE_TOPUP_25: str = ""
    PADDLE_PRICE_TOPUP_50: str = ""
    PADDLE_PRICE_PRO_MONTHLY: str = ""
    DODO_API_KEY: str = ""
    DODO_WEBHOOK_SECRET: str = ""
    DODO_ENVIRONMENT: str = "test_mode"
    DODO_PRODUCT_SINGLE: str = ""
    DODO_PRODUCT_BUNDLE: str = ""
    DODO_PRODUCT_ADDON_MANAGER: str = ""
    DODO_PRODUCT_TOPUP_25: str = ""
    DODO_PRODUCT_TOPUP_50: str = ""
    DODO_PRODUCT_PRO_MONTHLY: str = ""

    # AI Models
    GEMINI_API_KEY: str = ""

    # Line Manager, Scraper & Intelligence APIs
    APIFY_API_TOKEN: str = ""
    APIFY_LINKEDIN_PROFILE_ACTOR: str = "harvestapi/linkedin-profile-scraper"
    APIFY_LINKEDIN_JOBS_ACTOR: str = "curious_coder/linkedin-jobs-scraper"
    APIFY_INDEED_ACTOR: str = "misceres/indeed-scraper"
    BRIGHT_DATA_API_KEY: str = ""
    APOLLO_API_KEY: str = ""
    HUNTER_API_KEY: str = ""
    JSEARCH_API_KEY: str = Field(default="", description="RapidAPI key for JSearch live job search API")
    ENRICHMENT_MIN_DELAY_SECONDS: float = 0.0

    # Load .env file automatically
    model_config = SettingsConfigDict(env_file=os.path.join(os.path.dirname(__file__), ".env"), extra="ignore")


settings = Settings()

