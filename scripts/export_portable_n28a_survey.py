"""Export a 100% offline standalone HTML copy of the Block N28A Indoor Node Survey.

All five N28A floorplans (Aras 1-5), CSS, and JavaScript are embedded inside a
single self-contained `.html` file so surveyors can open it directly on phones,
tablets, or laptops inside Block N28A without Python, Flask, or internet access.

Usage:
    python scripts/export_portable_n28a_survey.py --out utm_n28a_indoor_survey.html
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
from app.services.n28a_survey_service import build_portable_n28a_survey_html


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a 100% offline standalone HTML file for the Block N28A Indoor Node Field Survey."
    )
    parser.add_argument(
        "--out",
        default="utm_n28a_indoor_survey.html",
        help="Destination HTML file path (default: utm_n28a_indoor_survey.html).",
    )
    args = parser.parse_args(argv)

    app = create_app()
    with app.test_request_context("/n28a-survey"):
        rendered = render_template("n28a_survey.html")
        portable_html = build_portable_n28a_survey_html(rendered)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(portable_html, encoding="utf-8")
    print(
        f"Wrote offline N28A indoor node survey file: {out_path} ({out_path.stat().st_size:,} bytes)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
