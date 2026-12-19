"""
services/system_monitor.py
--------------------------
In-memory observability buffer for the Admin God Mode System Health & Bug Monitor.

Tracks the most recent 100 anomalous requests (5xx, critical 4xx, slow requests
over 3.5 seconds, and bot failures) so administrators can review, mark fixed,
and clear resolved items without any external APM dependency.
"""

from __future__ import annotations

import os
import platform
import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone
from typing import Any, Deque, Dict, List, Optional

MAX_ERRORS = 100
SLOW_REQUEST_THRESHOLD_MS = 3500.0
CRITICAL_4XX_STATUSES = {400, 401, 402, 403, 404, 408, 409, 413, 422, 429}
SPIKE_WINDOW_SECONDS = 300.0

_lock = threading.RLock()
_errors: Deque[Dict[str, Any]] = deque(maxlen=MAX_ERRORS)
_started_at = time.monotonic()
_metrics: Dict[str, Any] = {
    "total_requests": 0,
    "server_errors": 0,
    "client_errors": 0,
    "slow_requests": 0,
    "bot_failures": 0,
    "total_duration_ms": 0.0,
}
_slow_timestamps: Deque[float] = deque(maxlen=1000)
_error_timestamps: Deque[float] = deque(maxlen=1000)
_request_timestamps: Deque[float] = deque(maxlen=5000)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _prune_timestamps(queue: Deque[float], now: float, window: float = SPIKE_WINDOW_SECONDS) -> int:
    cutoff = now - window
    while queue and queue[0] < cutoff:
        queue.popleft()
    return len(queue)


def _add_error_record(
    *,
    route: str,
    method: str,
    status_code: int,
    error_type: str,
    message: str,
    duration_ms: Optional[float] = None,
    source: str = "http",
    context: Optional[str] = None,
) -> Dict[str, Any]:
    now = time.monotonic()
    record = {
        "id": uuid.uuid4().hex[:16],
        "timestamp": _utc_now_iso(),
        "route": (route or "/")[:300],
        "method": (method or "GET").upper()[:10],
        "status_code": int(status_code or 0),
        "error_type": error_type,
        "message": (message or error_type)[:500],
        "duration_ms": round(float(duration_ms), 1) if duration_ms is not None else None,
        "resolved": False,
        "resolved_at": None,
        "source": source,
        "context": (context or "")[:200] or None,
    }
    with _lock:
        _errors.append(record)
        _error_timestamps.append(now)
    return dict(record)


def record_http_request(
    route: str,
    method: str,
    status_code: int,
    duration_ms: float,
    error_detail: Optional[str] = None,
    error_kind: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Record request metrics and persist an error entry when anomalous."""
    now = time.monotonic()
    status_code = int(status_code or 0)
    duration_ms = float(duration_ms or 0.0)
    is_slow = duration_ms >= SLOW_REQUEST_THRESHOLD_MS
    is_server_error = status_code >= 500
    is_critical_client_error = status_code in CRITICAL_4XX_STATUSES

    with _lock:
        _metrics["total_requests"] += 1
        _metrics["total_duration_ms"] += duration_ms
        _request_timestamps.append(now)
        if is_server_error:
            _metrics["server_errors"] += 1
        elif is_critical_client_error:
            _metrics["client_errors"] += 1
        if is_slow:
            _metrics["slow_requests"] += 1
            _slow_timestamps.append(now)

    if not (is_server_error or is_critical_client_error or is_slow):
        return None

    if is_server_error:
        error_type = error_kind or "server_error"
        message = error_detail or f"HTTP {status_code} on {method.upper()} {route}"
    elif is_critical_client_error:
        error_type = "client_error"
        message = f"HTTP {status_code} on {method.upper()} {route}"
    else:
        error_type = "slow_request"
        message = f"Slow response ({duration_ms:.0f} ms) on {method.upper()} {route}"

    return _add_error_record(
        route=route,
        method=method,
        status_code=status_code,
        error_type=error_type,
        message=message,
        duration_ms=duration_ms,
    )


def record_bot_failure(
    bot_name: str,
    error: BaseException | str,
    *,
    context: str = "",
    route: str = "/api/v1/bots",
) -> Dict[str, Any]:
    """Persist a handled pipeline/bot failure for admin triage."""
    message = f"{bot_name}: {error}"
    with _lock:
        _metrics["bot_failures"] += 1
    return _add_error_record(
        route=route,
        method="BOT",
        status_code=500,
        error_type=f"bot_failure:{bot_name}",
        message=message,
        source="bot",
        context=context,
    )


def mark_error_resolved(error_id: str, resolved: bool = True) -> Optional[Dict[str, Any]]:
    with _lock:
        for item in _errors:
            if item.get("id") == error_id:
                item["resolved"] = bool(resolved)
                item["resolved_at"] = _utc_now_iso() if resolved else None
                return dict(item)
    return None


def clear_resolved_errors() -> int:
    with _lock:
        kept = [item for item in _errors if not item.get("resolved")]
        removed = len(_errors) - len(kept)
        if removed:
            _errors.clear()
            _errors.extend(kept)
        if len(kept) == 0:
            _error_timestamps.clear()
        return removed


def reset_system_monitor_state() -> None:
    """Testing helper: wipe metrics and buffered errors."""
    with _lock:
        _errors.clear()
        _slow_timestamps.clear()
        _error_timestamps.clear()
        _request_timestamps.clear()
        _metrics.update(
            {
                "total_requests": 0,
                "server_errors": 0,
                "client_errors": 0,
                "slow_requests": 0,
                "bot_failures": 0,
                "total_duration_ms": 0.0,
            }
        )


def _is_configured(value: Any) -> bool:
    text = str(value or "").strip()
    if not text:
        return False
    lowered = text.lower()
    mock_prefixes = ("mock", "test_", "sk_test_mock", "pdl_mock", "dodo_mock", "aizasy_mock", "aizasyfake")
    return not lowered.startswith(mock_prefixes)


def _connector_status() -> Dict[str, bool]:
    from config import settings

    try:
        from services.enrichment_pipeline import get_connector_status

        connectors = get_connector_status()
    except Exception:
        connectors = {}

    gemini_key = str(getattr(settings, "GEMINI_API_KEY", "") or "").strip()
    stripe_key = str(getattr(settings, "STRIPE_SECRET_KEY", "") or "").strip()
    tap_key = str(getattr(settings, "TAP_API_KEY", "") or "").strip()
    paddle_key = str(getattr(settings, "PADDLE_API_KEY", "") or "").strip()
    return {
        "gemini": _is_configured(gemini_key) and not gemini_key.startswith(("AIzaSy_mock", "test_", "AIzaSyFake")),
        "jsearch": bool(connectors.get("jsearch_jobs", _is_configured(getattr(settings, "JSEARCH_API_KEY", "")))),
        "gmail_smtp": bool(
            connectors.get(
                "gmail_smtp",
                bool(str(getattr(settings, "SMTP_USER", "") or "").strip() and str(getattr(settings, "SMTP_APP_PASSWORD", "") or "").strip()),
            )
        ),
        "resend": bool(connectors.get("resend_email", _is_configured(getattr(settings, "RESEND_API_KEY", "")))),
        "stripe": _is_configured(stripe_key) and not stripe_key.startswith("sk_test_mock"),
        "tap": _is_configured(tap_key) and not tap_key.startswith("sk_test_mock"),
        "paddle": _is_configured(paddle_key) and not paddle_key.startswith("pdl_mock"),
        "google_oauth": _is_configured(getattr(settings, "GOOGLE_CLIENT_ID", "")),
    }


def _process_stats() -> Dict[str, Any]:
    stats: Dict[str, Any] = {
        "pid": os.getpid(),
        "platform": platform.platform(),
        "python_version": platform.python_version(),
        "threads": threading.active_count(),
        "memory_mb": None,
        "cpu_percent": None,
    }
    try:
        import psutil  # type: ignore

        proc = psutil.Process(os.getpid())
        stats["memory_mb"] = round(proc.memory_info().rss / (1024 * 1024), 1)
        stats["cpu_percent"] = round(proc.cpu_percent(interval=None), 1)
        stats["threads"] = proc.num_threads()
        return stats
    except Exception:
        pass
    try:
        with open("/proc/self/status", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        stats["memory_mb"] = round(int(parts[1]) / 1024.0, 1)
                    break
    except Exception:
        pass
    return stats


def check_database_health(db: Any = None) -> Dict[str, Any]:
    from sqlalchemy import text

    started = time.perf_counter()
    owns_session = False
    session = db
    try:
        if session is None:
            from database import SessionLocal

            session = SessionLocal()
            owns_session = True
        session.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return {"status": "connected", "latency_ms": latency_ms}
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 2)
        return {"status": "error", "latency_ms": latency_ms, "error": str(exc)[:200]}
    finally:
        if owns_session and session is not None:
            try:
                session.close()
            except Exception:
                pass


def get_system_monitor_snapshot(db: Any = None) -> Dict[str, Any]:
    now = time.monotonic()
    with _lock:
        total_requests = int(_metrics["total_requests"])
        total_duration_ms = float(_metrics["total_duration_ms"])
        slow_recent = _prune_timestamps(_slow_timestamps, now)
        error_recent = _prune_timestamps(_error_timestamps, now)
        requests_recent = _prune_timestamps(_request_timestamps, now, window=60.0)
        errors_list = [dict(item) for item in reversed(_errors)]
        metrics = dict(_metrics)

    open_errors = [item for item in errors_list if not item.get("resolved")]
    resolved_errors = [item for item in errors_list if item.get("resolved")]
    heavy_traffic_spike = slow_recent >= 3 or requests_recent >= 120
    error_spike = error_recent >= 5

    return {
        "status": "healthy" if not open_errors and not heavy_traffic_spike else "attention_needed",
        "timestamp": _utc_now_iso(),
        "uptime_seconds": int(max(0.0, now - _started_at)),
        "process": _process_stats(),
        "database": check_database_health(db),
        "connectors": _connector_status(),
        "traffic": {
            "total_requests": total_requests,
            "avg_latency_ms": round(total_duration_ms / total_requests, 2) if total_requests else 0.0,
            "slow_requests": metrics["slow_requests"],
            "slow_requests_last_5m": slow_recent,
            "requests_last_minute": requests_recent,
            "slow_threshold_ms": int(SLOW_REQUEST_THRESHOLD_MS),
            "heavy_traffic_spike": heavy_traffic_spike,
            "server_errors": metrics["server_errors"],
            "client_errors": metrics["client_errors"],
            "bot_failures": metrics["bot_failures"],
        },
        "spikes": {
            "heavy_traffic": heavy_traffic_spike,
            "error_burst": error_spike,
            "slow_requests_last_5m": slow_recent,
            "errors_last_5m": error_recent,
        },
        "errors": {
            "open": len(open_errors),
            "resolved": len(resolved_errors),
            "total": len(errors_list),
            "capacity": MAX_ERRORS,
            "items": errors_list,
        },
    }


def get_errors_snapshot() -> List[Dict[str, Any]]:
    with _lock:
        return [dict(item) for item in reversed(_errors)]
