"""Input validation helpers for API requests."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

VALID_PROFILES: tuple[str, ...] = ("wheelchair", "crutch", "stroller", "pedestrian")
VALID_WEATHERS: tuple[str, ...] = ("clear", "raining")
VALID_ISSUE_TYPES: tuple[str, ...] = (
    "blocked",
    "stairs_unmarked",
    "broken_lift",
    "uncut_kerb",
    "narrow_path",
    "steep_slope",
    "surface_damage",
    "flooding",
    "other",
)
VALID_REPORT_STATUSES: tuple[str, ...] = ("pending", "approved", "rejected", "resolved")
VALID_ADMIN_ACTIONS: tuple[str, ...] = ("approve", "reject", "resolve")

_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ValidationError(ValueError):
    """Raised when an incoming API request fails validation."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


def validate_route_request(payload: Any) -> dict[str, Any]:
    """Validate and normalize a POST /api/route payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    errors: dict[str, str] = {}

    start = str(payload.get("start", "")).strip()
    destination = str(payload.get("destination", "")).strip()
    profile = str(payload.get("profile", "")).strip().lower()

    if not start:
        errors["start"] = "Starting location is required."
    if not destination:
        errors["destination"] = "Destination location is required."

    if profile not in VALID_PROFILES:
        errors["profile"] = f"Profile must be one of: {', '.join(VALID_PROFILES)}."

    # Support weather="raining"/"clear", rain=True/False (Design 3.4), and raining=True/False
    if "weather" in payload and payload["weather"] is not None:
        weather = str(payload["weather"]).strip().lower()
        if weather not in VALID_WEATHERS:
            errors["weather"] = f"Weather must be one of: {', '.join(VALID_WEATHERS)}."
    elif "rain" in payload and payload["rain"] is not None:
        if not isinstance(payload["rain"], bool):
            errors["rain"] = "Field 'rain' must be a boolean."
            weather = "clear"
        else:
            weather = "raining" if payload["rain"] else "clear"
    elif "raining" in payload and payload["raining"] is not None:
        if not isinstance(payload["raining"], bool):
            errors["raining"] = "Field 'raining' must be a boolean."
            weather = "clear"
        else:
            weather = "raining" if payload["raining"] else "clear"
    else:
        weather = "clear"

    raw_time = payload.get("query_time")
    if raw_time is None:
        raw_time = payload.get("time")
    if raw_time is None or str(raw_time).strip() == "":
        query_time = datetime.now().strftime("%H:%M")
    else:
        query_time = str(raw_time).strip()
        if not _TIME_RE.match(query_time):
            errors["query_time"] = "query_time must be in 24-hour HH:MM format."

    if errors:
        raise ValidationError("Invalid route request parameters.", errors)

    return {
        "start": start,
        "destination": destination,
        "profile": profile,
        "weather": weather,
        "query_time": query_time,
    }


def validate_nearest_request(payload: Any) -> dict[str, float]:
    """Validate a POST /api/locations/nearest payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    errors: dict[str, str] = {}
    lat_val = payload.get("lat")
    lon_val = payload.get("lon")

    try:
        lat = float(lat_val)  # type: ignore[arg-type]
        if not (-90.0 <= lat <= 90.0):
            errors["lat"] = "Latitude must be between -90 and 90."
    except (TypeError, ValueError):
        lat = 0.0
        errors["lat"] = "Latitude must be a valid number."

    try:
        lon = float(lon_val)  # type: ignore[arg-type]
        if not (-180.0 <= lon <= 180.0):
            errors["lon"] = "Longitude must be between -180 and 180."
    except (TypeError, ValueError):
        lon = 0.0
        errors["lon"] = "Longitude must be a valid number."

    if errors:
        raise ValidationError("Invalid coordinates.", errors)

    return {"lat": lat, "lon": lon}


def validate_report_request(payload: Any) -> dict[str, Any]:
    """Validate a POST /api/reports payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    errors: dict[str, str] = {}

    location_label = str(payload.get("location_label", "")).strip()
    issue_type = str(payload.get("issue_type", "")).strip().lower()
    description = str(payload.get("description", "")).strip()
    edge_id = payload.get("edge_id")
    node_id = payload.get("node_id")
    is_temporary = payload.get("is_temporary", True)

    if not location_label:
        errors["location_label"] = "Location label is required."
    elif len(location_label) > 150:
        errors["location_label"] = "Location label must be 150 characters or fewer."

    if issue_type not in VALID_ISSUE_TYPES:
        errors["issue_type"] = (
            f"issue_type must be one of: {', '.join(VALID_ISSUE_TYPES)}."
        )

    if not description:
        errors["description"] = "Description is required."
    elif len(description) < 5:
        errors["description"] = "Description must be at least 5 characters."
    elif len(description) > 1000:
        errors["description"] = "Description must be 1000 characters or fewer."

    if not isinstance(is_temporary, bool):
        errors["is_temporary"] = "is_temporary must be a boolean."

    clean_edge_id = str(edge_id).strip() if edge_id not in (None, "") else None
    clean_node_id = str(node_id).strip() if node_id not in (None, "") else None

    if errors:
        raise ValidationError("Invalid report submission.", errors)

    return {
        "edge_id": clean_edge_id,
        "node_id": clean_node_id,
        "location_label": location_label,
        "issue_type": issue_type,
        "description": description,
        "is_temporary": is_temporary,
    }


def validate_admin_action(payload: Any) -> dict[str, str]:
    """Validate a PATCH /api/admin/reports/<id> payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    action = str(payload.get("action", "")).strip().lower()
    admin_note = str(payload.get("admin_note", "")).strip()

    errors: dict[str, str] = {}
    if action not in VALID_ADMIN_ACTIONS:
        errors["action"] = f"action must be one of: {', '.join(VALID_ADMIN_ACTIONS)}."
    if len(admin_note) > 500:
        errors["admin_note"] = "admin_note must be 500 characters or fewer."

    if errors:
        raise ValidationError("Invalid administrator review action.", errors)

    return {"action": action, "admin_note": admin_note}


def validate_login_request(payload: Any) -> dict[str, str]:
    """Validate POST /api/admin/login credentials."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", ""))
    if not username or not password:
        raise ValidationError(
            "Username and password are required.",
            {"credentials": "Both username and password must be provided."},
        )
    return {"username": username, "password": password}
