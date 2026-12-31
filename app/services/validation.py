"""Input validation helpers for API requests."""

from __future__ import annotations

import math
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


def _require_str_field(
    payload: dict[str, Any],
    field: str,
    errors: dict[str, str],
    *,
    required_msg: str | None = None,
    strip: bool = True,
) -> str:
    """Extract an optional/required string field without turning None/non-strings into literals."""
    raw = payload.get(field)
    if raw is None:
        if required_msg:
            errors[field] = required_msg
        return ""
    if not isinstance(raw, str):
        errors[field] = f"Field '{field}' must be a string."
        return ""
    value = raw.strip() if strip else raw
    if not value and required_msg:
        errors[field] = required_msg
    return value


def validate_route_request(payload: Any) -> dict[str, Any]:
    """Validate and normalize a POST /api/route payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    errors: dict[str, str] = {}

    start = _require_str_field(
        payload, "start", errors, required_msg="Starting location is required."
    )
    destination = _require_str_field(
        payload, "destination", errors, required_msg="Destination location is required."
    )
    raw_profile = _require_str_field(payload, "profile", errors)
    profile = raw_profile.lower()

    if "profile" not in errors and profile not in VALID_PROFILES:
        errors["profile"] = f"Profile must be one of: {', '.join(VALID_PROFILES)}."

    # Support weather="raining"/"clear", rain=True/False (Design 3.4), and raining=True/False
    if "weather" in payload and payload["weather"] is not None:
        if not isinstance(payload["weather"], str):
            errors["weather"] = f"Weather must be one of: {', '.join(VALID_WEATHERS)}."
            weather = "clear"
        else:
            weather = payload["weather"].strip().lower()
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
    if raw_time is None:
        query_time = datetime.now().strftime("%H:%M")
    elif not isinstance(raw_time, str):
        query_time = ""
        errors["query_time"] = "query_time must be in 24-hour HH:MM format."
    elif raw_time.strip() == "":
        query_time = datetime.now().strftime("%H:%M")
    else:
        query_time = raw_time.strip()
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

    lat = 0.0
    if isinstance(lat_val, bool) or lat_val is None:
        errors["lat"] = "Latitude must be a valid number."
    else:
        try:
            lat = float(lat_val)
            if not math.isfinite(lat) or not (-90.0 <= lat <= 90.0):
                errors["lat"] = "Latitude must be between -90 and 90."
        except (TypeError, ValueError):
            errors["lat"] = "Latitude must be a valid number."

    lon = 0.0
    if isinstance(lon_val, bool) or lon_val is None:
        errors["lon"] = "Longitude must be a valid number."
    else:
        try:
            lon = float(lon_val)
            if not math.isfinite(lon) or not (-180.0 <= lon <= 180.0):
                errors["lon"] = "Longitude must be between -180 and 180."
        except (TypeError, ValueError):
            errors["lon"] = "Longitude must be a valid number."

    if errors:
        raise ValidationError("Invalid coordinates.", errors)

    return {"lat": lat, "lon": lon}


def validate_report_request(payload: Any) -> dict[str, Any]:
    """Validate a POST /api/reports payload."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    errors: dict[str, str] = {}

    location_label = _require_str_field(
        payload, "location_label", errors, required_msg="Location label is required."
    )
    raw_issue_type = _require_str_field(payload, "issue_type", errors)
    issue_type = raw_issue_type.lower()
    description = _require_str_field(
        payload, "description", errors, required_msg="Description is required."
    )
    edge_id = payload.get("edge_id")
    node_id = payload.get("node_id")
    is_temporary = payload.get("is_temporary", True)

    if "location_label" not in errors and len(location_label) > 150:
        errors["location_label"] = "Location label must be 150 characters or fewer."

    if "issue_type" not in errors and issue_type not in VALID_ISSUE_TYPES:
        errors["issue_type"] = (
            f"issue_type must be one of: {', '.join(VALID_ISSUE_TYPES)}."
        )

    if "description" not in errors:
        if len(description) < 5:
            errors["description"] = "Description must be at least 5 characters."
        elif len(description) > 1000:
            errors["description"] = "Description must be 1000 characters or fewer."

    if not isinstance(is_temporary, bool):
        errors["is_temporary"] = "is_temporary must be a boolean."

    clean_edge_id: str | None = None
    if edge_id is not None:
        if not isinstance(edge_id, str):
            errors["edge_id"] = "Field 'edge_id' must be a string."
        else:
            clean_edge_id = edge_id.strip() or None

    clean_node_id: str | None = None
    if node_id is not None:
        if not isinstance(node_id, str):
            errors["node_id"] = "Field 'node_id' must be a string."
        else:
            clean_node_id = node_id.strip() or None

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

    errors: dict[str, str] = {}
    raw_action = _require_str_field(payload, "action", errors)
    action = raw_action.lower()
    admin_note = _require_str_field(payload, "admin_note", errors)

    if "action" not in errors and action not in VALID_ADMIN_ACTIONS:
        errors["action"] = f"action must be one of: {', '.join(VALID_ADMIN_ACTIONS)}."
    if "admin_note" not in errors and len(admin_note) > 500:
        errors["admin_note"] = "admin_note must be 500 characters or fewer."

    if errors:
        raise ValidationError("Invalid administrator review action.", errors)

    return {"action": action, "admin_note": admin_note}


def validate_login_request(payload: Any) -> dict[str, str]:
    """Validate POST /api/admin/login credentials."""
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")

    raw_username = payload.get("username")
    raw_password = payload.get("password")
    if not isinstance(raw_username, str) or not isinstance(raw_password, str):
        raise ValidationError(
            "Username and password are required.",
            {"credentials": "Both username and password must be provided."},
        )
    username = raw_username.strip()
    password = raw_password
    if not username or not password:
        raise ValidationError(
            "Username and password are required.",
            {"credentials": "Both username and password must be provided."},
        )
    return {"username": username, "password": password}
