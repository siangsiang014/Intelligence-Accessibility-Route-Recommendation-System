"""API blueprint registration and JSON error handlers."""

from __future__ import annotations

from flask import Blueprint, Flask, jsonify, request

from app.api.admin import admin_bp
from app.api.indoor import indoor_bp
from app.api.locations import locations_bp
from app.api.osm_survey import osm_survey_bp
from app.api.reports import reports_bp
from app.api.routes import routes_bp
from app.services.validation import ValidationError

api_bp = Blueprint("api", __name__, url_prefix="/api")
api_bp.register_blueprint(locations_bp)
api_bp.register_blueprint(routes_bp)
api_bp.register_blueprint(reports_bp)
api_bp.register_blueprint(admin_bp)
api_bp.register_blueprint(indoor_bp)
api_bp.register_blueprint(osm_survey_bp)


@api_bp.get("/health")
def health_check():
    return jsonify({"status": "ok"}), 200


def _wants_json_error() -> bool:
    return request.path.startswith("/api/") or (
        request.accept_mimetypes.best == "application/json"
        and not request.accept_mimetypes.accept_html
    )


def register_api(app: Flask) -> None:
    """Register the `/api` blueprint and structured JSON error handlers."""
    app.register_blueprint(api_bp)

    @app.errorhandler(ValidationError)
    def handle_validation_error(exc: ValidationError):
        return (
            jsonify(
                {
                    "error": "validation_error",
                    "message": exc.message,
                    "details": exc.details,
                }
            ),
            400,
        )

    @app.errorhandler(404)
    def handle_not_found(exc):
        if not _wants_json_error():
            return exc
        return (
            jsonify(
                {
                    "error": "not_found",
                    "message": "Requested resource was not found.",
                    "details": {},
                }
            ),
            404,
        )

    @app.errorhandler(405)
    def handle_method_not_allowed(exc):
        if not _wants_json_error():
            return exc
        return (
            jsonify(
                {
                    "error": "method_not_allowed",
                    "message": "HTTP method is not allowed for this endpoint.",
                    "details": {},
                }
            ),
            405,
        )

    @app.errorhandler(500)
    def handle_internal_error(exc):
        if not _wants_json_error():
            return exc
        return (
            jsonify(
                {
                    "error": "internal_server_error",
                    "message": "An unexpected server error occurred.",
                    "details": {},
                }
            ),
            500,
        )
