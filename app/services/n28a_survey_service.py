"""Block N28A interactive indoor node (POI / room directory) field survey service.

Supports the node-only N28A indoor survey workflow (no indoor edges or route
calculation) and packages a 100% offline portable single-file HTML bundle with
all five N28A floorplans (Aras 1-5) embedded as base64 data URLs.
"""

from __future__ import annotations

import base64
import json
import re
from pathlib import Path
from typing import Any

from app.services.indoor_service import INDOOR_BUILDINGS

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
POI_DATA_FILES: dict[str, Path] = {
    "N28A": STATIC_DIR / "data" / "n28a_indoor_nodes.json",
}


def load_indoor_poi_directory(building_id: str) -> dict[str, Any] | None:
    """Load surveyed indoor room/facility POI directory for a supported building.

    Returns ``None`` if ``building_id`` is not a recognized indoor building.
    For recognized buildings without a surveyed POI file yet (e.g. N28), returns
    an empty directory structure so the frontend degrades gracefully.
    """
    norm = str(building_id or "").strip().upper()
    if norm not in INDOOR_BUILDINGS:
        return None

    data_path = POI_DATA_FILES.get(norm)
    if data_path and data_path.exists():
        payload = json.loads(data_path.read_text(encoding="utf-8"))
        nodes = list(payload.get("nodes") or [])
        per_floor = {
            f"Aras {lvl}": sum(1 for n in nodes if int(n.get("level") or 0) == lvl)
            for lvl in range(1, 6)
        }
        return {
            "schema": payload.get("schema", "utm-iars-indoor-poi-v1"),
            "building_id": norm,
            "building_name": payload.get("building_name") or INDOOR_BUILDINGS[norm]["title"],
            "image_dimensions": {
                "width": int(INDOOR_BUILDINGS[norm]["image_width"]),
                "height": int(INDOOR_BUILDINGS[norm]["image_height"]),
            },
            "interactive_only": True,
            "summary": {
                "total_nodes": len(nodes),
                "verified_nodes": sum(
                    1 for n in nodes if n.get("verification_status") == "verified"
                ),
                "per_floor": per_floor,
            },
            "nodes": nodes,
        }

    meta = INDOOR_BUILDINGS[norm]
    return {
        "schema": "utm-iars-indoor-poi-v1",
        "building_id": norm,
        "building_name": meta["title"],
        "image_dimensions": {
            "width": int(meta["image_width"]),
            "height": int(meta["image_height"]),
        },
        "interactive_only": True,
        "summary": {
            "total_nodes": 0,
            "verified_nodes": 0,
            "per_floor": {f"Aras {lvl}": 0 for lvl in range(1, 6)},
        },
        "nodes": [],
    }


def get_n28a_floorplan_config(*, embed_images: bool = False) -> dict[str, Any]:
    """Return N28A floorplan metadata and calibrated portal anchors.

    When ``embed_images`` is True, each floor's ``image_url`` is replaced with a
    self-contained ``data:image/png;base64,...`` URI so the survey tool runs
    completely offline without Flask or internet access.
    """
    meta = INDOOR_BUILDINGS["N28A"]
    floors_out: list[dict[str, Any]] = []
    for fl in meta["floors"]:
        image_url = str(fl["image_url"])
        if embed_images:
            rel_path = image_url.removeprefix("/static/").lstrip("/")
            img_path = STATIC_DIR / rel_path
            if img_path.exists():
                b64 = base64.b64encode(img_path.read_bytes()).decode("ascii")
                image_url = f"data:image/png;base64,{b64}"
        floors_out.append(
            {
                "level": int(fl["level"]),
                "label": str(fl["label"]),
                "short_label": str(fl["short_label"]),
                "image_url": image_url,
                "width": int(fl["width"]),
                "height": int(fl["height"]),
            }
        )

    anchors = [
        {
            "node_id": "N28A_ENT",
            "name": "N28A Main Entrance",
            "level": 1,
            "indoor_x": 673.0,
            "indoor_y": 150.0,
            "lat": 1.564727,
            "lon": 103.637297,
        },
        {
            "node_id": "N28A_L2",
            "name": "Keluar",
            "level": 2,
            "indoor_x": 1003.0,
            "indoor_y": 247.0,
            "lat": 1.564685,
            "lon": 103.637470,
        },
    ]

    return {
        "building_id": meta["building_id"],
        "name": meta["name"],
        "title": meta["title"],
        "default_level": int(meta["default_level"]),
        "reference_position": list(meta["reference_position"]),
        "image_width": int(meta["image_width"]),
        "image_height": int(meta["image_height"]),
        "anchors": anchors,
        "floors": floors_out,
    }


def build_portable_n28a_survey_html(rendered_html: str) -> str:
    """Package `/n28a-survey` into a 100% offline, zero-dependency single HTML file.

    Inlines all local CSS, all five N28A floorplan PNG images (Aras 1-5) as
    base64 data URIs, and the N28A survey JavaScript as a standard script so it
    opens cleanly via `file://` on laptops, tablets, and phones with no server
    and no internet connection required.
    """
    css_files = [
        "css/style.css",
        "css/responsive.css",
        "css/indoor.css",
        "css/n28a_survey.css",
    ]
    combined_css = "\n\n".join(
        f"/* === {rel} === */\n{(STATIC_DIR / rel).read_text(encoding='utf-8')}"
        for rel in css_files
        if (STATIC_DIR / rel).exists()
    )
    combined_css = combined_css.replace("</style>", "<\\/style>")

    embedded_cfg = get_n28a_floorplan_config(embed_images=True)
    cfg_json = json.dumps(embedded_cfg, separators=(",", ":")).replace("</", "<\\/")

    js_raw = (STATIC_DIR / "js" / "n28a_survey.js").read_text(encoding="utf-8")
    js_no_export = re.sub(r"(?m)^export\s+", "", js_raw).replace("</script>", "<\\/script>")
    inline_js = (
        "<script>\n"
        "window.__UTM_N28A_PORTABLE__ = true;\n"
        f"window.__UTM_N28A_CONFIG__ = {cfg_json};\n"
        "</script>\n"
        f"<script>\n(function () {{\n'use strict';\n{js_no_export}\n}})();\n</script>"
    )

    html = rendered_html
    # Strip local stylesheet links and replace with a single inline <style> block
    html = re.sub(
        r'<link\s+rel="stylesheet"\s+href="[^"]*?/static/css/[^"]+"\s*/?>\s*',
        "",
        html,
    )
    html = html.replace("</head>", f"<style>\n{combined_css}\n</style>\n</head>", 1)

    # Neutralize Flask-only top navigation links so offline file:// never breaks
    html = re.sub(
        r'<nav aria-label="Main navigation">.*?</nav>',
        '<nav aria-label="Main navigation"><span style="font-size:13px;font-weight:600;color:var(--muted);">Block N28A · Offline Room Node Survey</span></nav>',
        html,
        flags=re.DOTALL,
    )
    html = re.sub(
        r'<a class="brand" href="[^"]*"',
        '<a class="brand" href="#main-content"',
        html,
    )
    # Remove server-only cross links inside the portable copy
    html = re.sub(
        r'<a[^>]*class="n28a-cross-link"[^>]*>.*?</a>',
        "",
        html,
        flags=re.DOTALL,
    )
    html = re.sub(
        r'<a[^>]*id="btn-n28a-portable"[^>]*>.*?</a>',
        "",
        html,
        flags=re.DOTALL,
    )

    # Inline initial floorplan img src so file:// never fires a broken /static/ request
    first_floor_uri = embedded_cfg["floors"][0]["image_url"]
    html = re.sub(
        r'(<img\s+id="n28a-floor-img"[^>]*?\ssrc=")[^"]*(")',
        lambda m: f"{m.group(1)}{first_floor_uri}{m.group(2)}",
        html,
        count=1,
    )

    # Replace external ES module script tag with inline self-contained bundle
    html = re.sub(
        r'<script\s+type="module"\s+src="[^"]*?/static/js/n28a_survey\.js"\s*></script>',
        lambda _m: inline_js,
        html,
        count=1,
    )
    return html
