"""Flask application factory for the Intelligent Accessibility Route Recommendation System."""

from __future__ import annotations

from typing import Any

from flask import Flask, redirect, render_template, session, url_for

from app.api import register_api
from app.config import Config
from app.database.connection import close_db, init_db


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
    def report_page():
        return render_template("report.html")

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
