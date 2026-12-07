import os
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["TESTING"] = "true"
os.environ["SMTP_USER"] = ""
os.environ["SMTP_APP_PASSWORD"] = ""
"""
tests/conftest.py
-----------------
Pytest fixtures for FLEXIR.AI backend testing.
Uses SQLite in-memory with StaticPool for fast, isolated unit test execution.
"""

from typing import Generator
from unittest.mock import MagicMock, patch
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from sqlalchemy.dialects.sqlite.base import SQLiteTypeCompiler
SQLiteTypeCompiler.visit_JSONB = lambda self, type_, **kw: "JSON"
# Use in-memory SQLite for tests (fast, isolated)
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
engine.dispose = lambda: None  # Keep in-memory SQLite alive across TestClient lifespan
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

import database
database.engine = engine
database.SessionLocal = TestingSessionLocal

from database import get_db
from main import app
from models import Base, Profile, User
from services.auth_service import create_access_token, get_password_hash


@pytest.fixture(scope="function")
def db_session() -> Generator[Session, None, None]:
    """Create a fresh database schema for each test."""
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient with overridden database dependency."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def test_user(db_session: Session) -> User:
    """Creates a verified test user with 5 credits."""
    user = User(
        email="candidate@flexir.ai",
        hashed_password=get_password_hash("TestPassword123!"),
        credits=5,
        vacancy_credits=5,
        contact_credits=2,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def auth_headers(test_user: User) -> dict[str, str]:
    """Returns valid JWT authorization headers for test_user."""
    token = create_access_token(subject=str(test_user.id))
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def test_profile(db_session: Session, test_user: User) -> Profile:
    """Creates a pre-completed profile for test_user so Bot 3 & 4 can run."""
    profile = Profile(
        user_id=test_user.id,
        first_name="Ahmed",
        last_name="Al-Mansoor",
        current_location="Dubai, UAE",
        skills=["Python", "FastAPI", "SQLAlchemy", "PostgreSQL", "Docker"],
        experience=[
            {
                "title": "Backend Engineer",
                "company": "Tech Corp UAE",
                "duration": "2022 - Present",
                "highlights": ["Built high-throughput payment gateways", "Optimized DB queries"],
            }
        ],
        education=[{"degree": "B.Sc. Computer Science", "institution": "American University of Sharjah"}],
        completion_percentage=100,
    )
    db_session.add(profile)
    db_session.commit()
    db_session.refresh(profile)
    return profile


@pytest.fixture(autouse=True)
def mock_gemini():
    """Mocks Google Gemini API responses for all test runs."""
    with patch("google.genai.Client") as mock_client_cls:
        mock_client = MagicMock()
        def mock_generate_content(*args, **kwargs):
            prompt = str(kwargs.get("contents") or (args[1] if len(args) > 1 else ""))
            resp = MagicMock()
            if "outreach" in prompt.lower() or "recipient:" in prompt.lower():
                resp.text = "I noticed the Sales Executive opening at Careem. With proven strengths, I am an immediate fit. Would love to connect."
            else:
                resp.text = (
                    '{"fit_score": 88, "matched_skills": ["Python", "FastAPI"], '
                    '"missing_skills": ["Kubernetes"], "predicted_assessments": [{"type": "technical_coding"}]}'
                )
            return resp
        mock_client.models.generate_content.side_effect = mock_generate_content
        mock_client_cls.return_value = mock_client
        yield mock_client

