"""Administrator authentication and report verification endpoints."""

from __future__ import annotations

from functools import wraps
from typing import Any, Callable

from flask import Blueprint, current_app, jsonify, request, session
from werkzeug.security import check_password_hash

from app.database import repository
from app.database.connection import get_db
from app.services.report_service import (
    ReportNotFoundError,
    ReportStateConflictError,
    review_report,
)
from app.services.security import (
    check_rate_limit,
    clear_rate_limit_key,
    ensure_csrf_token,
    record_rate_limit_hit,
    verify_admin_csrf,
)
from app.services.validation import (
    VALID_REPORT_STATUSES,
    ValidationError,
    validate_admin_action,
    validate_login_request,
)

admin_bp = Blueprint("admin_api", __name__)


def require_admin(view_func: Callable[..., Any]) -> Callable[..., Any]:
    """Protect administrator endpoints with a server-side session check."""

    @wraps(view_func)
    def wrapped(*args: Any, **kwargs: Any) -> Any:
        if not session.get("admin_id"):
            return (
                jsonify(
                    {
                        "error": "unauthorized",
                        "message": "Administrator authentication is required.",
                        "details": {},
                    }
                ),
                401,
            )
        return view_func(*args, **kwargs)

    return wrapped


@admin_bp.before_request
def protect_admin_csrf():
    return verify_admin_csrf()


@admin_bp.post("/admin/login")
def admin_login():
    limit = int(current_app.config.get("ADMIN_LOGIN_RATE_LIMIT", 10))
    window_s = int(current_app.config.get("ADMIN_LOGIN_RATE_WINDOW_S", 300))
    rate_blocked = check_rate_limit(
        "admin_login_fail", limit=limit, window_s=window_s, record_hit=False
    )
    if rate_blocked is not None:
        return rate_blocked

    payload = request.get_json(silent=True)
    creds = validate_login_request(payload)
    conn = get_db()
    admin = repository.get_admin_by_username(conn, creds["username"])

    if admin is None or not check_password_hash(
        admin["password_hash"], creds["password"]
    ):
        record_rate_limit_hit("admin_login_fail", window_s=window_s)
        return (
            jsonify(
                {
                    "error": "unauthorized",
                    "message": "Invalid username or password.",
                    "details": {},
                }
            ),
            401,
        )

    clear_rate_limit_key("admin_login_fail")
    session.clear()
    session["admin_id"] = admin["admin_id"]
    session["admin_username"] = admin["username"]
    csrf_token = ensure_csrf_token()

    return (
        jsonify(
            {
                "authenticated": True,
                "username": admin["username"],
                "csrf_token": csrf_token,
            }
        ),
        200,
    )


@admin_bp.post("/admin/logout")
def admin_logout():
    session.clear()
    return jsonify({"authenticated": False}), 200


@admin_bp.get("/admin/session")
def admin_session():
    if session.get("admin_id"):
        return (
            jsonify(
                {
                    "authenticated": True,
                    "username": session.get("admin_username"),
                    "csrf_token": ensure_csrf_token(),
                }
            ),
            200,
        )
    return jsonify({"authenticated": False}), 200


@admin_bp.get("/admin/reports")
@require_admin
def list_admin_reports():
    status = request.args.get("status", "").strip().lower() or None
    if status is not None and status not in VALID_REPORT_STATUSES:
        raise ValidationError(
            "Invalid report status filter.",
            {"status": f"Must be one of: {', '.join(VALID_REPORT_STATUSES)}."},
        )
    conn = get_db()
    reports = repository.list_reports(conn, status=status)
    return jsonify({"reports": reports, "count": len(reports)}), 200


@admin_bp.patch("/admin/reports/<int:report_id>")
@require_admin
def patch_admin_report(report_id: int):
    payload = request.get_json(silent=True)
    cleaned = validate_admin_action(payload)
    conn = get_db()
    try:
        result = review_report(
            conn,
            report_id=report_id,
            action=cleaned["action"],
            admin_id=int(session["admin_id"]),
            admin_note=cleaned["admin_note"],
        )
    except ReportNotFoundError as exc:
        return (
            jsonify(
                {
                    "error": "not_found",
                    "message": str(exc),
                    "details": {},
                }
            ),
            404,
        )
    except ReportStateConflictError as exc:
        return (
            jsonify(
                {
                    "error": "invalid_state_transition",
                    "message": str(exc),
                    "details": {"status": str(exc)},
                }
            ),
            409,
        )
    return jsonify(result), 200
