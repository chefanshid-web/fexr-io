"""
tests/test_password_auth.py
---------------------------
Tests for Email + Password registration/login, bcrypt hashing, wrong-password 401,
Super-Admin God Mode with Admin-only Email OTP 2FA, and legacy passwordless admin migration.
"""

from unittest.mock import patch
from models import User


def test_register_requires_minimum_6_char_password(client):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "shortpw@gmail.com", "password": "12345"},
    )
    assert res.status_code == 422


def test_register_and_login_regular_user_without_otp(client, db_session):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "Mobile.User@gmail.com", "password": "secret"},
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    assert reg_data["role"] == "user"
    assert reg_data["is_admin"] is False
    assert reg_data["is_super_admin"] is False
    assert reg_data["requires_otp"] is False
    assert reg_data["access_token"]
    assert reg_data["refresh_token"]

    user = db_session.query(User).filter(User.email == "mobile.user@gmail.com").first()
    assert user is not None
    assert user.hashed_password is not None
    assert user.hashed_password != "secret"
    assert user.credits == 1

    # Duplicate registration returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"email": "mobile.user@gmail.com", "password": "secret"},
    )
    assert dup.status_code == 409

    # JSON login on /auth/login succeeds without OTP for regular users
    login_json = client.post(
        "/api/v1/auth/login",
        json={"email": "MOBILE.USER@gmail.com", "password": "secret"},
    )
    assert login_json.status_code == 200, login_json.text
    login_data = login_json.json()
    assert login_data["role"] == "user"
    assert login_data["is_admin"] is False
    assert login_data["is_super_admin"] is False
    assert login_data["requires_otp"] is False
    assert login_data["access_token"]

    # OAuth2 form-data login on /auth/login also succeeds
    login_form = client.post(
        "/api/v1/auth/login",
        data={"username": "mobile.user@gmail.com", "password": "secret"},
    )
    assert login_form.status_code == 200, login_form.text
    assert login_form.json()["role"] == "user"

    # Regular user cannot access admin endpoints
    admin_check = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {login_data['access_token']}"},
    )
    assert admin_check.status_code == 403


def test_login_wrong_password_and_unknown_user_return_401(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "candidate.lock@gmail.com", "password": "validpass1"},
    )
    assert reg.status_code == 201

    wrong_json = client.post(
        "/api/v1/auth/login",
        json={"email": "candidate.lock@gmail.com", "password": "wrongpassword"},
    )
    assert wrong_json.status_code == 401

    wrong_form = client.post(
        "/api/v1/auth/login",
        data={"username": "candidate.lock@gmail.com", "password": "bad"},
    )
    assert wrong_form.status_code == 401

    unknown = client.post(
        "/api/v1/auth/login",
        json={"email": "doesnotexist@gmail.com", "password": "validpass1"},
    )
    assert unknown.status_code == 401


def test_super_admin_requires_password_and_emailed_otp_2fa(client):
    sent_codes = []

    def capture_otp(email, code):
        sent_codes.append((email, code))
        return True

    with patch("api.v1.auth.send_otp_email", side_effect=capture_otp):
        # 1. Registering ADMIN_EMAIL triggers email OTP before issuing JWT
        reg = client.post(
            "/api/v1/auth/register",
            json={"email": "ChefAnshid@gmail.com", "password": "TestAdminPassword2026"},
        )
        assert reg.status_code == 201, reg.text
        reg_data = reg.json()
        assert reg_data["requires_otp"] is True
        assert reg_data["access_token"] is None
        assert reg_data["is_admin"] is True
        assert reg_data["is_super_admin"] is True
        assert reg_data["role"] == "admin"
        assert len(sent_codes) == 1
        assert sent_codes[0][0] == "chefanshid@gmail.com"

        # 2. Wrong password on /auth/login is rejected with 401 and does NOT send OTP
        bad_login = client.post(
            "/api/v1/auth/login",
            json={"email": "chefanshid@gmail.com", "password": "WrongAdminPassword"},
        )
        assert bad_login.status_code == 401
        assert len(sent_codes) == 1

        # 3. Direct /request-otp for ADMIN_EMAIL cannot bypass password check
        bypass_req = client.post(
            "/api/v1/auth/request-otp",
            json={"email": "chefanshid@gmail.com"},
        )
        assert bypass_req.status_code == 400

        # 4. Correct password triggers a fresh emailed OTP
        login = client.post(
            "/api/v1/auth/login",
            json={"email": "chefanshid@gmail.com", "password": "TestAdminPassword2026"},
        )
        assert login.status_code == 200, login.text
        login_data = login.json()
        assert login_data["requires_otp"] is True
        assert login_data["access_token"] is None
        assert len(sent_codes) == 2
        fresh_code = sent_codes[1][1]

        # 5. Verifying emailed OTP issues Admin JWT with God Mode
        verify = client.post(
            "/api/v1/auth/verify-otp",
            json={"email": "chefanshid@gmail.com", "code": fresh_code},
        )
        assert verify.status_code == 200, verify.text
        v_data = verify.json()
        assert v_data["access_token"]
        assert v_data["is_admin"] is True
        assert v_data["is_super_admin"] is True
        assert v_data["role"] == "admin"

        users_res = client.get(
            "/api/v1/admin/users",
            headers={"Authorization": f"Bearer {v_data['access_token']}"},
        )
        assert users_res.status_code == 200


def test_legacy_passwordless_admin_initializes_password_via_emailed_otp(client, db_session):
    legacy_admin = User(
        email="chefanshid@gmail.com",
        hashed_password=None,
        auth_provider="otp",
        role="admin",
        is_superuser=True,
        credits=9999,
    )
    db_session.add(legacy_admin)
    db_session.commit()

    sent_codes = []

    def capture_otp(email, code):
        sent_codes.append((email, code))
        return True

    with patch("api.v1.auth.send_otp_email", side_effect=capture_otp):
        step1 = client.post(
            "/api/v1/auth/login",
            json={"email": "chefanshid@gmail.com", "password": "NewAdminPassword99"},
        )
        assert step1.status_code == 200
        assert step1.json()["requires_otp"] is True
        assert len(sent_codes) == 1

        step2 = client.post(
            "/api/v1/auth/verify-otp",
            json={
                "email": "chefanshid@gmail.com",
                "code": sent_codes[0][1],
                "password": "NewAdminPassword99",
            },
        )
        assert step2.status_code == 200
        assert step2.json()["access_token"]

    db_session.refresh(legacy_admin)
    assert legacy_admin.hashed_password is not None

    # Subsequent login enforces the newly initialized password
    wrong_pw = client.post(
        "/api/v1/auth/login",
        json={"email": "chefanshid@gmail.com", "password": "DifferentPassword"},
    )
    assert wrong_pw.status_code == 401
