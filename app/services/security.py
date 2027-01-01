"""Rate-limiting and CSRF helpers for IARS API endpoints."""

from __future__ import annotations

import secrets
import time
from typing import Any
from urllib.parse import urlsplit

from flask import current_app, jsonify, request, session

_FORM_CSRF_MIMETYPES = frozenset(
    {
        "application/x-www-form-urlencoded",
        "multipart/form-data",
        "text/plain",
    }
)


def _client_ip() -> str:
    forwarded = request.headers.get("X-Forwarded-For", "")
    if forwarded:
        return forwarded.split(",")[0].strip() or "unknown"
    return request.remote_addr or "unknown"


def _bucket_timestamps(bucket: str, key: str, window_s: int) -> list[float]:
    store: dict[tuple[str, str], list[float]] = current_app.extensions.setdefault(
        "iars_rate_limits", {}
    )
    now = time.monotonic()
    cutoff = now - max(1, window_s)
    entries = [ts for ts in store.get((bucket, key), []) if ts > cutoff]
    store[(bucket, key)] = entries
    return entries


def check_rate_limit(
    bucket: str,
    *,
    limit: int,
    window_s: int,
    record_hit: bool = True,
) -> tuple[Any, int] | None:
    """Check per-IP sliding-window rate limit; return a 429 Flask response tuple if exceeded."""
    if limit <= 0:
        return None
    ip = _client_ip()
    entries = _bucket_timestamps(bucket, ip, window_s)
    if len(entries) >= limit:
        retry_after = max(1, int(round(window_s - (time.monotonic() - entries[0]))))
        resp = jsonify(
            {
                "error": "rate_limited",
                "message": "Too many requests. Please wait before trying again.",
                "details": {"retry_after_seconds": retry_after},
            }
        )
        resp.headers["Retry-After"] = str(retry_after)
        return resp, 429

    if record_hit:
        entries.append(time.monotonic())
    return None


def record_rate_limit_hit(bucket: str, *, window_s: int) -> None:
    """Explicitly record a rate-limit event (e.g. a failed login attempt)."""
    entries = _bucket_timestamps(bucket, _client_ip(), window_s)
    entries.append(time.monotonic())


def clear_rate_limit_key(bucket: str) -> None:
    """Clear recorded hits for the current client IP after a successful authentication."""
    store: dict[tuple[str, str], list[float]] = current_app.extensions.setdefault(
        "iars_rate_limits", {}
    )
    store.pop((bucket, _client_ip()), None)


def ensure_csrf_token() -> str:
    """Return or generate a per-session CSRF token for authenticated admin sessions."""
    token = session.get("csrf_token")
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def verify_admin_csrf() -> tuple[Any, int] | None:
    """Reject cross-origin or HTML-form CSRF requests on state-changing admin endpoints."""
    if request.method not in ("POST", "PATCH", "PUT", "DELETE"):
        return None

    mimetype = (request.mimetype or "").strip().lower()
    if mimetype in _FORM_CSRF_MIMETYPES:
        return (
            jsonify(
                {
                    "error": "csrf_blocked",
                    "message": "Form-encoded submissions are not permitted on admin API endpoints.",
                    "details": {},
                }
            ),
            403,
        )

    expected_host = (request.host or "").strip().lower()
    origin = request.headers.get("Origin", "").strip()
    referer = request.headers.get("Referer", "").strip()

    if origin:
        origin_host = urlsplit(origin).netloc.strip().lower()
        if not origin_host or origin_host != expected_host:
            return (
                jsonify(
                    {
                        "error": "csrf_origin_mismatch",
                        "message": "Cross-origin request blocked.",
                        "details": {},
                    }
                ),
                403,
            )
    elif referer:
        referer_host = urlsplit(referer).netloc.strip().lower()
        if not referer_host or referer_host != expected_host:
            return (
                jsonify(
                    {
                        "error": "csrf_origin_mismatch",
                        "message": "Cross-origin referer blocked.",
                        "details": {},
                    }
                ),
                403,
            )

    sent_token = request.headers.get("X-CSRF-Token")
    if sent_token is not None:
        expected_token = session.get("csrf_token")
        if not isinstance(expected_token, str) or not secrets.compare_digest(
            sent_token, expected_token
        ):
            return (
                jsonify(
                    {
                        "error": "csrf_token_invalid",
                        "message": "Invalid CSRF token.",
                        "details": {},
                    }
                ),
                403,
            )

    return None
