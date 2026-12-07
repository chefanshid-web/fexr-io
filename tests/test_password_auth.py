"""
tests/test_password_auth.py
---------------------------
Tests for Email + Password registration/login, bcrypt hashing, wrong-password 401,
Super-Admin God Mode promotion (chefanshid@gmail.com), and legacy OTP compatibility.
"""

from models import User


def test_register_requires_minimum_6_char_password(client):
    res = client.post(
        "/api/v1/auth/register",
        json={"email": "shortpw@gmail.com", "password": "12345"},
    )
    assert res.status_code == 422


def test_register_and_login_regular_user_json_and_form(client, db_session):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "Mobile.User@gmail.com", "password": "secret"},
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    assert reg_data["role"] == "user"
    assert reg_data["is_admin"] is False
    assert reg_data["is_super_admin"] is False
    assert "access_token" in reg_data
    assert "refresh_token" in reg_data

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

    # JSON login on /auth/login succeeds
    login_json = client.post(
        "/api/v1/auth/login",
        json={"email": "MOBILE.USER@gmail.com", "password": "secret"},
    )
    assert login_json.status_code == 200, login_json.text
    login_data = login_json.json()
    assert login_data["role"] == "user"
    assert login_data["is_admin"] is False
    assert login_data["is_super_admin"] is False
    assert "access_token" in login_data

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


def test_super_admin_god_mode_on_register_and_login(client):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "ChefAnshid@gmail.com", "password": "SuperSecretPassword2026"},
    )
    assert reg.status_code == 201, reg.text
    reg_data = reg.json()
    assert reg_data["is_admin"] is True
    assert reg_data["is_super_admin"] is True
    assert reg_data["role"] == "admin"

    # Login preserves Super-Admin God Mode flags and admin endpoint access
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "chefanshid@gmail.com", "password": "SuperSecretPassword2026"},
    )
    assert login.status_code == 200, login.text
    login_data = login.json()
    assert login_data["is_admin"] is True
    assert login_data["is_super_admin"] is True
    assert login_data["role"] == "admin"

    users_res = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {login_data['access_token']}"},
    )
    assert users_res.status_code == 200
