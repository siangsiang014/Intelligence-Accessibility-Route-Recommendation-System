"""Hard IF-THEN accessibility constraints (Design report Table 3.2).

Rule evaluation order (first failing rule wins, reason codes reused from
the API's existing vocabulary):
R5  blocked walkway                     -> "edge_blocked"
R6  broken lift / outside lift hours    -> "facility_out_of_service" /
                                            "outside_operating_hours"
R1  wheelchair steps > 0                -> "stairs_excluded"
R3  stroller steps > 0                  -> "stairs_excluded"
R2  wheelchair uncut kerb               -> "uncut_kerb_excluded"
R4  stroller uncut kerb                 -> "uncut_kerb_excluded"
R7  wheelchair width < 0.815 m          -> "width_too_narrow"
R8  wheelchair slope > 8 deg            -> "slope_too_steep"
    wheelchair disputed data            -> "disputed_data"

Edges that pass but carry unknown-stairs or disputed data remain usable
and return a warning code instead of a blocking code.

All attribute comparisons are string comparisons against the database
enumerations in app/database/schema.sql; slope_deg and width_m may be
None and unknown values never block except the wheelchair data-trust
rules above (report Section 2: never assume unknown is accessible).
"""

from __future__ import annotations

from typing import Any

from app.cognitive.mobility_profiles import MobilityProfile, get_profile

#: Reason code for an edge excluded by the disputed-data rule.
REASON_DISPUTED = "disputed_data"

#: Reason codes that are warnings: the edge stays usable.
WARNING_CODES: frozenset[str] = frozenset(
    {"unknown_stairs", "unknown_slope", REASON_DISPUTED}
)


def _parse_hhmm(value: str) -> int | None:
    """Convert "HH:MM" to minutes since midnight; None if unparseable."""
    try:
        hours, minutes = value.split(":")
        return int(hours) * 60 + int(minutes)
    except (ValueError, AttributeError):
        return None


def _is_edge_open_at(edge: dict[str, Any], query_time: str) -> bool:
    """True if the edge is open at ``query_time`` (rule R6, hours check).

    Supports ranges crossing midnight (e.g. "22:00-06:00"): open from the
    start time to midnight and from midnight to the end time. Edges with
    missing or unparseable ``open_hours`` are always open.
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
    # Crosses midnight: e.g. 22:00-06:00 -> open 22:00-24:00 and 00:00-06:00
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
    """Evaluate the Table 3.2 hard rules for one edge.

    Args:
        edge: Edge dict as returned by app.database.repository.list_edges.
        profile: Profile id or a MobilityProfile instance.
        query_time: "HH:MM" 24-hour time for the R6 hours check.

    Returns:
        (allowed, reason):
          * (True, None) — usable, no data caveat;
          * (True, "unknown_stairs") — usable, stairs unknown (non-wheelchair);
          * (True, "disputed_data") — usable, verification disputed;
          * (False, reason) — excluded, blocking reason code.
    """
    if not isinstance(profile, MobilityProfile):
        profile = get_profile(profile)

    # R5: blocked walkway (all profiles)
    if edge.get("is_blocked"):
        return False, "edge_blocked"

    # R6: broken lift (all profiles)
    if not edge.get("in_service", 1):
        return False, "facility_out_of_service"

    # R6: request time outside lift/edge operating hours (all profiles)
    if not _is_edge_open_at(edge, query_time):
        return False, "outside_operating_hours"

    # R1 / R3: steps > 0 removes the edge (wheelchair, stroller)
    stairs = edge.get("stairs")
    if profile.exclude_steps and _has_steps(edge):
        return False, "stairs_excluded"

    # R2 / R4: uncut kerb removes the edge (wheelchair, stroller)
    kerb = str(edge.get("kerb", "unknown")).strip().lower()
    if profile.exclude_uncut_kerb and kerb == "uncut":
        return False, "uncut_kerb_excluded"

    # R7: wheelchair width below 0.815 m (ADA 2010 403.5.1)
    width = edge.get("width_m")
    if (
        profile.min_width_m is not None
        and width is not None
        and float(width) < profile.min_width_m
    ):
        return False, "width_too_narrow"

    # R8: wheelchair slope above 8 deg removes the edge. Missing slope
    # never triggers R8 (warning only, handled in the data-trust block).
    slope = edge.get("slope_deg")
    if (
        profile.max_slope_deg is not None
        and slope is not None
        and float(slope) > profile.max_slope_deg
    ):
        return False, "slope_too_steep"

    # Data trust: unknown stairs warn; disputed data blocked for wheelchair
    if stairs == "unknown":
        return True, "unknown_stairs"
    if slope is None:
        return True, "unknown_slope"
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
          blocking reason codes found among excluded edges (warning codes
          are not included; they surface later as per-edge warnings).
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
