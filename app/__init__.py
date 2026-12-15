"""Minimal Flask setup for local frontend development."""

from flask import Flask, render_template


def create_app():
    """Create the application without requiring database or routing services."""
    app = Flask(__name__)

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/report")
    def report():
        return render_template("report.html")

    return app
