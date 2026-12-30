"""Export a standalone, zero-install HTML copy of the UTM OSM Field Survey Editor.

Teammates can open the exported `.html` file directly in Chrome, Safari, or Edge on
their laptops or phones (via WhatsApp, Google Drive, or GitHub Pages) without installing
Python or running Flask.

Usage:
    python scripts/export_portable_osm_survey.py --out utm_osm_field_survey.html
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from flask import render_template

from app import create_app
from app.services.osm_survey_service import build_portable_osm_survey_html


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a standalone portable HTML file for the UTM OSM Field Survey Editor."
    )
    parser.add_argument(
        "--out",
        default="utm_osm_field_survey.html",
        help="Destination HTML file path (default: utm_osm_field_survey.html).",
    )
    args = parser.parse_args(argv)

    app = create_app()
    with app.test_request_context("/survey"):
        rendered = render_template("osm_survey.html")
        portable_html = build_portable_osm_survey_html(rendered)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(portable_html, encoding="utf-8")
    print(f"Wrote portable OSM field survey file: {out_path} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
