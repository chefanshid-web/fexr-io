"""
services/rate_limiter.py
------------------------
Bounded in-memory sliding-window rate limiter and streaming upload reader
to protect Render 512MB RAM and AI/PDF/OCR endpoints from abuse.
"""

from __future__ import annotations

from collections import OrderedDict
import threading
import time
from typing import Optional

from fastapi import HTTPException, Request, UploadFile, status


def extract_client_ip(request: Optional[Request]) -> str:
    """Resolves originating client IP behind Cloudflare/Render reverse proxies."""
    if request is None:
        return "unknown"
    for header in ("cf-connecting-ip", "x-forwarded-for", "x-real-ip"):
        raw = request.headers.get(header, "")
        if raw:
            first_ip = raw.split(",")[0].strip()
            if first_ip:
                return first_ip
    return request.client.host if request.client and request.client.host else "unknown"


class SlidingWindowRateLimiter:
    """
    Thread-safe, memory-bounded sliding-window rate limiter.
    Evicts stale buckets and caps total tracked keys so memory cannot grow unbounded.
    """

    def __init__(self, max_buckets: int = 4096) -> None:
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, list[float]] = OrderedDict()
        self._max_buckets = max(64, int(max_buckets))
        self._last_prune = 0.0

    def check(
        self,
        key: str,
        limit: int,
        window_seconds: int,
        detail: str = "Too many requests. Please wait a moment before trying again.",
    ) -> None:
        now = time.monotonic()
        cutoff = now - float(window_seconds)

        with self._lock:
            # Periodic global prune of expired buckets to keep RAM flat
            if now - self._last_prune > max(30.0, float(window_seconds)):
                expired_keys = [
                    k for k, ts_list in self._buckets.items()
                    if not ts_list or ts_list[-1] <= cutoff
                ]
                for k in expired_keys:
                    self._buckets.pop(k, None)
                self._last_prune = now

            history = [t for t in self._buckets.get(key, []) if t > cutoff]
            if len(history) >= limit:
                retry_after = max(1, int(window_seconds - (now - history[0])))
                self._buckets[key] = history
                self._buckets.move_to_end(key)
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail,
                    headers={"Retry-After": str(retry_after)},
                )

            history.append(now)
            self._buckets[key] = history
            self._buckets.move_to_end(key)

            while len(self._buckets) > self._max_buckets:
                self._buckets.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


rate_limiter = SlidingWindowRateLimiter()


def enforce_rate_limit(
    request: Optional[Request],
    scope: str,
    limit: int,
    window_seconds: int,
    user_id: Optional[object] = None,
    detail: Optional[str] = None,
) -> None:
    """Enforces a scoped sliding-window rate limit keyed by user ID or client IP."""
    ip = extract_client_ip(request)
    actor = f"u:{user_id}" if user_id is not None else f"ip:{ip}"
    key = f"{scope}:{actor}"
    rate_limiter.check(
        key=key,
        limit=limit,
        window_seconds=window_seconds,
        detail=detail or "Too many requests. Please slow down and try again shortly.",
    )


async def read_upload_with_limit(
    upload_file: UploadFile,
    max_bytes: int,
    chunk_size: int = 512 * 1024,
) -> bytes:
    """
    Streams an UploadFile in chunks and aborts immediately with HTTP 413 if it
    exceeds max_bytes, preventing large uploads from exhausting Render RAM.
    """
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await upload_file.read(chunk_size)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                chunks.clear()
                raise HTTPException(
                    status_code=413,
                    detail=f"Uploaded file exceeds the {max_bytes // (1024 * 1024)} MB limit.",
                )
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        chunks.clear()
        try:
            await upload_file.close()
        except Exception:
            pass
