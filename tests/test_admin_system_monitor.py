"""
tests/test_admin_system_monitor.py
----------------------------------
Tests for the Admin God Mode System Health & Bug Monitor:
  - Admin-only access (non-admin gets 403 on all monitor endpoints)
  - Live snapshot shape (DB health, uptime, process stats, connectors, traffic, spikes)
  - Anomalous request capture (5xx, critical 4xx, slow >3.5s, bot failures)
  - Error resolve / reopen / clear-resolved lifecycle and 100-entry buffer cap
"""

from unittest.mock import patch

import pytest

from models import User
from services.auth_service import create_access_token
from services import system_monitor


@pytest.fixture(autouse=True)
def _reset_monitor_state():
    system_monitor.reset_system_monitor_state()
    yield
    system_monitor.reset_system_monitor_state()


def _admin_headers(db_session):
    admin_user = User(
        email="chefanshid@gmail.com",
        role="admin",
        is_superuser=True,
        is_active=True,
        credits=9999,
        vacancy_credits=9999,
        contact_credits=9999,
    )
    db_session.add(admin_user)
    db_session.commit()
    token = create_access_token(subject=str(admin_user.id))
    return {"Authorization": f"Bearer {token}"}


def _normal_headers(db_session):
    user = User(
        email="monitor-normal@example.com",
        hashed_password="x",
        is_active=True,
        credits=5,
        vacancy_credits=5,
        contact_credits=2,
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(subject=str(user.id))
    return {"Authorization": f"Bearer {token}"}


def test_system_monitor_requires_admin(client, db_session):
    normal_headers = _normal_headers(db_session)

    assert client.get("/api/v1/admin/system-monitor", headers=normal_headers).status_code == 403
    assert client.get("/api/v1/admin/system-monitor/errors", headers=normal_headers).status_code == 403
    assert (
        client.patch(
            "/api/v1/admin/system-monitor/errors/does-not-exist/resolve",
            headers=normal_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/system-monitor/clear-resolved",
            headers=normal_headers,
        ).status_code
        == 403
    )


def test_system_monitor_snapshot_contains_health_connectors_and_spikes(client, db_session):
    admin_headers = _admin_headers(db_session)

    resp = client.get("/api/v1/admin/system-monitor", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()

    assert body["status"] == "healthy"
    assert body["database"]["status"] == "connected"
    assert isinstance(body["database"]["latency_ms"], (int, float))
    assert body["uptime_seconds"] >= 0
    assert body["process"]["pid"] > 0
    assert "threads" in body["process"]
    assert "memory_mb" in body["process"]
    assert "python_version" in body["process"]

    expected_connectors = {
        "gemini",
        "jsearch",
        "gmail_smtp",
        "resend",
        "stripe",
        "tap",
        "paddle",
        "google_oauth",
    }
    assert expected_connectors.issubset(set(body["connectors"].keys()))
    assert all(isinstance(value, bool) for value in body["connectors"].values())

    assert body["traffic"]["slow_threshold_ms"] == 3500
    assert body["traffic"]["heavy_traffic_spike"] is False
    assert body["spikes"]["heavy_traffic"] is False
    assert body["spikes"]["error_burst"] is False
    assert body["errors"]["open"] == 0
    assert body["errors"]["resolved"] == 0
    assert body["errors"]["capacity"] == 100
    assert body["errors"]["items"] == []


def test_system_monitor_db_failure_reported_not_raised(client, db_session):
    admin_headers = _admin_headers(db_session)
    with patch.object(system_monitor, "check_database_health", return_value={"status": "error", "latency_ms": 5.0, "error": "boom"}):
        resp = client.get("/api/v1/admin/system-monitor", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["database"]["status"] == "error"


def test_system_monitor_records_errors_and_resolution_lifecycle(client, db_session):
    admin_headers = _admin_headers(db_session)

    # Fast successful request is ignored.
    assert system_monitor.record_http_request("/api/v1/fast", "GET", 200, 120.0) is None

    # Slow request (>3.5s) is captured.
    slow = system_monitor.record_http_request("/api/v1/slow", "POST", 200, 4200.0)
    assert slow is not None
    assert slow["error_type"] == "slow_request"

    # 5xx and critical 4xx are captured.
    server_error = system_monitor.record_http_request("/api/v1/boom", "GET", 500, 25.0)
    critical_client = system_monitor.record_http_request("/api/v1/missing", "DELETE", 404, 5.0)
    assert server_error["error_type"] == "server_error"
    assert critical_client["error_type"] == "client_error"

    # Bot failures are captured separately.
    bot_failure = system_monitor.record_bot_failure("MatcherBot", ValueError("bad json"), context="application_id=42")
    assert bot_failure["error_type"] == "bot_failure:MatcherBot"
    assert "bad json" in bot_failure["message"]

    snap = client.get("/api/v1/admin/system-monitor", headers=admin_headers).json()
    assert snap["errors"]["open"] == 4
    assert snap["errors"]["resolved"] == 0
    assert snap["traffic"]["slow_requests"] == 1
    assert snap["traffic"]["server_errors"] == 1
    assert snap["traffic"]["bot_failures"] == 1
    assert snap["errors"]["items"][0]["id"] == bot_failure["id"]  # newest first

    # One-click Mark Fixed.
    resolved = client.patch(
        f"/api/v1/admin/system-monitor/errors/{bot_failure['id']}/resolve",
        headers=admin_headers,
    )
    assert resolved.status_code == 200
    resolved_body = resolved.json()
    assert resolved_body["updated"] is True
    assert resolved_body["error"]["resolved"] is True
    assert resolved_body["error"]["resolved_at"] is not None

    # Status filter endpoint.
    open_errors = client.get(
        "/api/v1/admin/system-monitor/errors?status=open", headers=admin_headers
    ).json()
    assert open_errors["count"] == 3
    resolved_errors = client.get(
        "/api/v1/admin/system-monitor/errors?status=resolved", headers=admin_headers
    ).json()
    assert resolved_errors["count"] == 1

    snap_after = client.get("/api/v1/admin/system-monitor", headers=admin_headers).json()
    assert snap_after["errors"]["open"] == 3
    assert snap_after["errors"]["resolved"] == 1

    # Reopen then resolve again, then clear resolved.
    reopened = client.patch(
        f"/api/v1/admin/system-monitor/errors/{bot_failure['id']}/resolve?resolved=false",
        headers=admin_headers,
    )
    assert reopened.status_code == 200
    assert reopened.json()["error"]["resolved"] is False
    assert reopened.json()["error"]["resolved_at"] is None

    client.patch(
        f"/api/v1/admin/system-monitor/errors/{bot_failure['id']}/resolve",
        headers=admin_headers,
    )
    cleared = client.post("/api/v1/admin/system-monitor/clear-resolved", headers=admin_headers)
    assert cleared.status_code == 200
    assert cleared.json()["cleared"] == 1
    after_clear = client.get("/api/v1/admin/system-monitor", headers=admin_headers).json()
    assert after_clear["errors"]["resolved"] == 0
    assert after_clear["errors"]["open"] == 3

    # Unknown error id -> 404.
    assert (
        client.patch(
            "/api/v1/admin/system-monitor/errors/unknown-id/resolve",
            headers=admin_headers,
        ).status_code
        == 404
    )


def test_system_monitor_middleware_captures_real_404_and_slow_spikes(client, db_session):
    admin_headers = _admin_headers(db_session)

    missing = client.get("/api/v1/monitor-route-that-does-not-exist")
    assert missing.status_code == 404

    snap = client.get("/api/v1/admin/system-monitor", headers=admin_headers).json()
    assert snap["errors"]["open"] == 1
    item = snap["errors"]["items"][0]
    assert item["error_type"] == "client_error"
    assert item["status_code"] == 404
    assert "monitor-route-that-does-not-exist" in item["route"]

    # Three slow requests within the 5-minute window trigger a heavy-traffic spike.
    for idx in range(3):
        system_monitor.record_http_request(f"/api/v1/slow-{idx}", "GET", 200, 5000.0)
    spiked = client.get("/api/v1/admin/system-monitor", headers=admin_headers).json()
    assert spiked["spikes"]["slow_requests_last_5m"] == 3
    assert spiked["spikes"]["heavy_traffic"] is True
    assert spiked["traffic"]["heavy_traffic_spike"] is True
    assert spiked["status"] == "attention_needed"


def test_system_monitor_error_buffer_caps_at_100():
    for idx in range(105):
        system_monitor.record_bot_failure("PrepBot", RuntimeError(f"failure {idx}"))
    errors = system_monitor.get_errors_snapshot()
    assert len(errors) == 100
    assert "failure 104" in errors[0]["message"]
    # Oldest five were evicted.
    assert all("failure 0" not in item["message"] for item in errors)
