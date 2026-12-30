"""Flask application factory for the Intelligent Accessibility Route Recommendation System."""

from __future__ import annotations

from typing import Any

from flask import Flask, Response, redirect, render_template, session, url_for

from app.api import register_api
from app.config import Config
from app.database.connection import close_db, init_db
from app.services.n28a_survey_service import build_portable_n28a_survey_html
from app.services.osm_survey_service import build_portable_osm_survey_html


def create_app(config_override: type[Any] | dict[str, Any] | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    app.config.from_object(Config)

    if isinstance(config_override, dict):
        app.config.update(config_override)
    elif config_override is not None:
        app.config.from_object(config_override)

    app.teardown_appcontext(close_db)
    register_api(app)

    # Page routes for Member 3's Jinja templates
    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/report")
    def report():
        return render_template("report.html")

    @app.get("/survey")
    def osm_survey():
        return render_template("osm_survey.html")

    @app.get("/survey/portable")
    def osm_survey_portable():
        html = build_portable_osm_survey_html(render_template("osm_survey.html"))
        return Response(
            html,
            mimetype="text/html; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="utm_osm_field_survey.html"'
            },
        )

    @app.get("/osm-survey")
    def osm_survey_alias():
        return redirect(url_for("osm_survey"))

    @app.get("/indoor-survey")
    def indoor_survey():
        return render_template("indoor_survey.html")

    @app.get("/n28a-survey")
    def n28a_survey():
        return render_template("n28a_survey.html")

    @app.get("/n28a-survey/portable")
    def n28a_survey_portable():
        html = build_portable_n28a_survey_html(render_template("n28a_survey.html"))
        return Response(
            html,
            mimetype="text/html; charset=utf-8",
            headers={
                "Content-Disposition": 'attachment; filename="utm_n28a_indoor_survey.html"'
            },
        )

    @app.get("/indoor-n28a")
    def n28a_survey_alias():
        return redirect(url_for("n28a_survey"))

    @app.get("/admin/login")
    def admin_login_page():
        return render_template("admin_login.html")

    @app.get("/admin")
    def admin_dashboard_page():
        if not session.get("admin_id"):
            return redirect(url_for("admin_login_page"))
        return render_template("admin.html")

    with app.app_context():
        init_db()

    return app
