"""Hard IF-THEN accessibility constraints (Issue #4, part 1: rules R-style).

``check_edge`` evaluates the rule base in a fixed order — blocked, service
status, opening hours, stairs, kerb, slope, width, and finally the data-trust
rules for disputed attributes. The first failing rule wins and returns a
machine-readable reason code. Edges that pass every rule but carry missing or
disputed data remain usable and return a warning code instead.

All attribute comparisons are string comparisons against the database
enumerations in app/database/schema.sql (``"yes"``/``"no"``/``"unknown"``
etc.); slope_deg and width_m may be None and are never rejected solely for
being unknown — that case triggers a warning, not a block, except where the
profile explicitly distrusts unknown data (wheelchair stairs).
"""

from __future__ import annotations

from typing import Any

from app.cognitive.mobility_profiles import MobilityProfile, get_profile

#: Reason code for an edge excluded by the disputed-data rule.
REASON_DISPUTED = "disputed_data"

#: Reason codes that are warnings: the edge stays usable.
WARNING_CODES: frozenset[str] = frozenset({"unknown_stairs", REASON_DISPUTED})


def _parse_hhmm(value: str) -> int | None:
    """Convert "HH:MM" to minutes since midnight; None if unparseable."""
    try:
        hours, minutes = value.split(":")
        return int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None


def _is_edge_open_at(edge: dict[str, Any], query_time: str) -> bool:
    """True if the edge is open at ``query_time``.

    Supports ranges crossing midnight (e.g. "22:00-06:00"): a range is
    considered open when query_time lies inside either the main interval or
    the wrapped tail before midnight + head after midnight. Edges without
    usable ``open_hours`` are always open.
    """
    open_hours = edge.get("open_hours")
    if not open_hours or "-" not in str(open_hours):
        return True
    parts = str(open_hours).split("-", 1)
    start_m = _parse_hhmm(parts[0].strip())
    end_m = _parse_hhmm(parts[1].strip())
    query_m = _parse_hhmm(query_time)
    if start_m is None or end_m is None or query_m is None:
        return True
    if start_m <= end_m:
        return start_m <= query_m <= end_m
    # Crosses midnight: e.g. 22:00-06:00 -> open from 22:00 to 24:00 and 00:00 to 06:00
    return query_m >= start_m or query_m <= end_m


def _has_steps(edge: dict[str, Any]) -> bool:
    """True when stairs are confirmed (stairs == "yes" or stair_count > 0)."""
    if edge.get("stairs") == "yes":
        return True
    stair_count = edge.get("stair_count")
    return stair_count is not None and int(stair_count) > 0


def check_edge(
    edge: dict[str, Any], profile: str | MobilityProfile, query_time: str
) -> tuple[bool, str | None]:
    """Evaluate all hard rules for one edge.

    Args:
        edge: Edge dict as returned by app.database.repository.list_edges.
        profile: Profile id or a MobilityProfile instance.
        query_time: "HH:MM" 24-hour time used for opening-hours rules.

    Returns:
        (allowed, reason):
          * (True, None) — usable, no data caveat;
          * (True, "unknown_stairs") — usable, but ``stairs`` is unknown;
          * (True, "disputed_data") — usable, but verification is disputed;
          * (False, reason) — excluded, reason is a blocking reason code
            (e.g. "edge_blocked", "facility_out_of_service",
            "outside_operating_hours", "stairs_excluded",
            "unknown_stairs_excluded", "uncut_kerb_excluded",
            "slope_too_steep", "width_too_narrow", "disputed_data").
    """
    if not isinstance(profile, MobilityProfile):
        profile = get_profile(profile)

    # 1. Blocked walkway (R5)
    if edge.get("is_blocked"):
        return False, "edge_blocked"

    # 2. Broken lift / out of service (R6)
    if not edge.get("in_service", 1):
        return False, "facility_out_of_service"

    # 3. Opening hours (R6)
    if not _is_edge_open_at(edge, query_time):
        return False, "outside_operating_hours"

    # 4. Stairs (R1/R3 and per-profile unknown-stairs handling)
    stairs = edge.get("stairs")
    if not profile.allow_stairs:
        if _has_steps(edge):
            return False, "stairs_excluded"
        if stairs == "unknown":
            if not profile.allow_unknown_stairs:
                return False, "unknown_stairs_excluded"
            return True, "unknown_stairs"

    # 4b. Kerb (R2/R4): uncut kerbs exclude wheelchair and stroller profiles.
    kerb = str(edge.get("kerb", "unknown")).strip().lower()
    if profile.excludes_uncut_kerb and kerb == "uncut":
        return False, "uncut_kerb_excluded"

    # 5. Slope (hard limit; unknown slope never blocks, only warns later)
    slope = edge.get("slope_deg")
    if (
        profile.max_slope_deg is not None
        and slope is not None
        and float(slope) > profile.max_slope_deg
    ):
        return False, "slope_too_steep"

    # 6. Width (hard limit; unknown width never blocks)
    width = edge.get("width_m")
    if (
        profile.min_width_m is not None
        and width is not None
        and float(width) < profile.min_width_m
    ):
        return False, "width_too_narrow"

    # 7. Data trust: disputed verification status
    if edge.get("verification_status") == "disputed":
        if not profile.allow_disputed:
            return False, REASON_DISPUTED
        return True, REASON_DISPUTED

    return True, None


def filter_edges(
    edges: list[dict[str, Any]], profile: str | MobilityProfile, query_time: str
) -> tuple[list[dict[str, Any]], set[str]]:
    """Apply check_edge to every edge.

    Args:
        edges: All graph edges (including blocked ones).
        profile: Profile id or MobilityProfile instance.
        query_time: "HH:MM" evaluation time.

    Returns:
        (usable_edges, blocking_reasons):
          usable_edges preserves input order; blocking_reasons is the set of
          blocking reason codes found among excluded edges (warning codes are
          not included; they surface later as per-edge warnings).
    """
    if not isinstance(profile, MobilityProfile):
        profile = get_profile(profile)

    usable: list[dict[str, Any]] = []
    blocking_reasons: set[str] = set()
    for edge in edges:
        allowed, reason = check_edge(edge, profile, query_time)
        if allowed:
            usable.append(edge)
        elif reason:
            blocking_reasons.add(reason)
    return usable, blocking_reasons
