from datetime import datetime, timedelta, timezone
import pytest
from models import OTPCode, User
from services.auth_service import get_password_hash
from conftest import TestingSessionLocal

def test_verify_otp_admin_email_gets_admin_role(client):
    # Admin email verification returns role="admin" and is_admin=True
    res = client.post("/api/v1/auth/verify-otp", json={"email": "chefanshid@gmail.com", "code": "777888"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["role"] == "admin"
    assert data["is_admin"] is True
    assert "access_token" in data

def test_verify_otp_regular_gmail_gets_user_role(client):
    # Seed OTP for regular user
    code = "123456"
    db = TestingSessionLocal()
    try:
        db.add(OTPCode(
            email="candidate.flexir@gmail.com",
            code_hash=get_password_hash(code),
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=10),
            is_used=False
        ))
        db.commit()
    finally:
        db.close()

    res = client.post("/api/v1/auth/verify-otp", json={"email": "candidate.flexir@gmail.com", "code": code})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["role"] == "user"
    assert data["is_admin"] is False
    assert "access_token" in data

def test_request_otp_rejects_non_gmail_address(client):
    res = client.post("/api/v1/auth/request-otp", json={"email": "candidate@yahoo.com"})
    assert res.status_code == 400
    assert "gmail" in res.json()["detail"].lower()
