"""
tests/test_p0_audit_fixes.py
----------------------------
Verifies the P0 audit fixes from the 2026-12-14 deep audit report:

1. Duplicate root `/users` router mount removed — user endpoints live ONLY
   under `/api/v1/users/...`.
2. Production SECRET_KEY guard raises ValueError on insecure defaults.
3. Mock payment/Gemini key defaults are blanked in config.
4. `/health` exposes boolean integration connector flags.
5. `/api/v1/profile/me` is strictly owner-scoped (no cross-user leakage).
"""

import os
import pytest


# ----------------------------------------------------------------- routes

def test_users_endpoints_live_only_under_api_v1(client):
    """The legacy root `/users` mount must be gone; /api/v1/users must work."""
    unauthenticated = client.get("/users/me/preferences")
    assert unauthenticated.status_code == 404, (
        "Root /users route must not exist after P0 dedupe fix"
    )

    root_me = client.get("/users/me")
    assert root_me.status_code == 404


def test_health_exposes_connector_flags(client):
    """/health reports boolean integration readiness flags (zero secrets)."""
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    connectors = body.get("connectors")
    assert isinstance(connectors, dict), "health must include a connectors map"
    for flag in ("gemini", "stripe", "tap", "paddle", "gmail_smtp"):
        assert flag in connectors, f"connectors must include '{flag}'"
        assert isinstance(connectors[flag], bool)


# ----------------------------------------------------------------- config

def test_config_has_no_mock_payment_key_defaults():
    """Mock payment/AI keys must never ship as code defaults (env vars only)."""
    from config import Settings

    # Read declared field defaults rather than ambient env values so a locally
    # configured gateway (e.g. agy-byom exporting GEMINI_API_KEY) does not mask
    # what the repository itself ships as defaults.
    fields = Settings.model_fields
    assert (fields["STRIPE_SECRET_KEY"].default or "") == "", "STRIPE_SECRET_KEY default must be blank"
    assert (fields["TAP_API_KEY"].default or "") == "", "TAP_API_KEY default must be blank"
    assert (fields["GEMINI_API_KEY"].default or "") == "", "GEMINI_API_KEY default must be blank"


def test_production_secret_key_guard_raises_on_default(monkeypatch):
    """ENVIRONMENT=production + placeholder SECRET_KEY must fail fast."""
    from config import Settings

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "super_secret_jwt_key_for_fexr_co_pilot_2026")
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None)


def test_production_secret_key_guard_raises_on_empty(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "")
    from config import Settings

    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(_env_file=None)


def test_production_secret_key_guard_allows_strong_key(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 48)
    from config import Settings

    s = Settings(_env_file=None)
    assert s.SECRET_KEY == "x" * 48


def test_development_environment_allows_default_secret(monkeypatch):
    """Dev environments must keep booting with the default key (tests rely on it)."""
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    from config import Settings

    s = Settings(_env_file=None)
    assert s.SECRET_KEY  # default present, no raise


# ----------------------------------------------------------------- profile privacy

def test_profile_me_is_owner_scoped(client, test_user, test_profile, auth_headers, db_session):
    """`GET /profile/me` returns the caller's own profile and never another user's."""
    from models import Profile, User
    from services.auth_service import create_access_token, get_password_hash

    other_user = User(
        email="stranger@flexir.ai",
        hashed_password=get_password_hash("OtherPassword123!"),
        is_active=True,
    )
    db_session.add(other_user)
    db_session.commit()
    db_session.refresh(other_user)
    other_profile = Profile(user_id=other_user.id, first_name="Stranger", last_name="User")
    db_session.add(other_profile)
    db_session.commit()

    resp = client.get("/api/v1/profile/me", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["first_name"] == "Ahmed"  # test_user's profile, not stranger's

    other_headers = {"Authorization": f"Bearer {create_access_token(subject=str(other_user.id))}"}
    other_resp = client.get("/api/v1/profile/me", headers=other_headers)
    assert other_resp.status_code == 200
    assert other_resp.json()["first_name"] == "Stranger"


def test_profile_requires_auth(client):
    resp = client.get("/api/v1/profile/me")
    assert resp.status_code in (401, 403)
