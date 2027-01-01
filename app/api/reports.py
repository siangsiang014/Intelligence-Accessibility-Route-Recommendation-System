"""Public user report submission endpoint."""

from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request

from app.database.connection import get_db
from app.services.report_service import submit_report
from app.services.security import check_rate_limit
from app.services.validation import validate_report_request

reports_bp = Blueprint("reports_api", __name__)


@reports_bp.post("/reports")
def create_report():
    rate_blocked = check_rate_limit(
        "report_submit",
        limit=int(current_app.config.get("REPORT_SUBMIT_RATE_LIMIT", 15)),
        window_s=int(current_app.config.get("REPORT_SUBMIT_RATE_WINDOW_S", 300)),
    )
    if rate_blocked is not None:
        return rate_blocked

    payload = request.get_json(silent=True)
    cleaned = validate_report_request(payload)
    conn = get_db()
    report = submit_report(conn, cleaned)
    return (
        jsonify(
            {
                "report_id": report["report_id"],
                "status": report["status"],
                "report": report,
                "message": "Report submitted for administrator verification.",
            }
        ),
        201,
    )
