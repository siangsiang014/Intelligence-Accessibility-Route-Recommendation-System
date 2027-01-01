"""Template-based explanation and warnings for a computed route (Issue #4).

Builds the single ``explanation`` string and the ``warnings`` list required
by docs/api_specification.md section 5:

* explanation — extra distance vs the Dijkstra baseline, stair sections
  avoided, covered share of the route (only claimed for rain when it is
  actually raining) and the step-free status.
* warnings — one entry per category: difficult segments (factor >=
  threshold), unverified/incomplete edges, disputed edges, unknown-stairs
  edges and stale edges (observed_date older than ``stale_days`` or
  missing).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

#: Default number of days (about six months) after which an edge counts as
#: stale; same value as the backend setting DATA_STALE_DAYS.
DEFAULT_STALE_DAYS = 183


def _has_steps(edge: dict[str, Any]) -> bool:
    """True when stairs are confirmed (stairs == "yes" or stair_count > 0)."""
    if edge.get("stairs") == "yes":
        return True
    stair_count = edge.get("stair_count")
    return stair_count is not None and int(stair_count) > 0


def _covered_fraction(edge: dict[str, Any]) -> float:
    """Covered share of an edge: 1.0 / 0.5 / 0.0 (unknown counts 0.0)."""
    covered = str(edge.get("covered", "unknown")).strip().lower()
    if covered == "yes":
        return 1.0
    if covered == "partial":
        return 0.5
    return 0.0


def is_stale(edge: dict[str, Any], stale_days: int = DEFAULT_STALE_DAYS) -> bool:
    """True when observed_date is older than ``stale_days`` or missing/invalid."""
    observed = edge.get("observed_date")
    if not observed:
        return True
    try:
        obs = datetime.strptime(str(observed), "%Y-%m-%d").date()
    except ValueError:
        return True
    return (date.today() - obs).days > stale_days


def covered_ratio(edges: list[dict[str, Any]]) -> float:
    """Distance-weighted fraction of the route that is covered."""
    total = sum(float(e["distance_m"]) for e in edges)
    if total <= 0:
        return 0.0
    covered = sum(float(e["distance_m"]) * _covered_fraction(e) for e in edges)
    return round(covered / total, 2)


def is_step_free(edges: list[dict[str, Any]]) -> bool:
    """True when no edge on the route has confirmed or unknown stairs."""
    return all(
        e.get("stairs") == "no" and not _has_steps(e) for e in edges
    )


def build_warnings(
    edges: list[dict[str, Any]],
    *,
    edge_factors: dict[str, float],
    difficult_threshold: float = 2.0,
    stale_days: int = DEFAULT_STALE_DAYS,
) -> list[str]:
    """Collect data-quality and difficulty warnings for the route's edges."""
    warnings: list[str] = []

    difficult = [
        e["edge_id"]
        for e in edges
        if edge_factors.get(e["edge_id"], 1.0) >= difficult_threshold
    ]
    if difficult:
        warnings.append(
            f"{len(difficult)} segment(s) may still be difficult "
            f"(difficulty >= {difficult_threshold:.1f}): {', '.join(difficult)}."
        )

    unverified = [
        e["edge_id"]
        for e in edges
        if e.get("verification_status") not in ("verified", "disputed")
        or _has_missing_data(e)
    ]
    if unverified:
        warnings.append(
            f"{len(unverified)} segment(s) have unverified or incomplete "
            f"accessibility data: {', '.join(unverified)}."
        )

    disputed = [
        e["edge_id"] for e in edges if e.get("verification_status") == "disputed"
    ]
    if disputed:
        warnings.append(
            f"{len(disputed)} segment(s) have disputed accessibility data: "
            f"{', '.join(disputed)}."
        )

    unknown_stairs = [
        e["edge_id"] for e in edges if e.get("stairs") == "unknown"
    ]
    if unknown_stairs:
        warnings.append(
            f"{len(unknown_stairs)} segment(s) have unknown stair status: "
            f"{', '.join(unknown_stairs)}."
        )

    stale = [e["edge_id"] for e in edges if is_stale(e, stale_days)]
    if stale:
        warnings.append(
            f"{len(stale)} segment(s) were surveyed more than {stale_days} days "
            f"ago or are undated: {', '.join(stale)}."
        )

    return warnings


def _has_missing_data(edge: dict[str, Any]) -> bool:
    """True when any accessibility attribute is missing/unknown."""
    return (
        edge.get("stairs") == "unknown"
        or edge.get("surface") == "unknown"
        or edge.get("covered") == "unknown"
        or edge.get("slope_deg") is None
        or edge.get("width_m") is None
    )


def build_explanation(
    *,
    total_distance_m: float,
    baseline_distance_m: float | None,
    stairs_avoided: int,
    covered_ratio_value: float,
    step_free: bool,
    profile: str,
    weather: str,
) -> str:
    """Compose the single explanation string for a reachable route."""
    parts: list[str] = []

    extra_m: float | None = None
    if baseline_distance_m is not None:
        extra_m = round(max(0.0, total_distance_m - baseline_distance_m), 1)

    if extra_m is not None and extra_m > 0 and stairs_avoided > 0:
        parts.append(
            f"This route is {extra_m:.0f} m longer than the shortest route "
            f"because it avoids {stairs_avoided} stair section(s)."
        )
    else:
        parts.append(f"Recommended {total_distance_m:.0f} m route for {profile}.")
        if step_free:
            parts.append("Route is step-free.")

    cover_pct = int(round(covered_ratio_value * 100))
    if weather == "raining":
        parts.append(f"{cover_pct}% of the route is covered for rain.")
    else:
        parts.append(f"{cover_pct}% of the route is covered.")

    return " ".join(parts)


def build_unreachable_explanation(
    *,
    profile: str,
    query_time: str,
    blocking_reasons: list[str],
) -> str:
    """Compose the explanation string for the unreachable case."""
    text = (
        f"No feasible route found for the {profile} profile under active "
        f"constraints at {query_time}."
    )
    if blocking_reasons:
        text += f" Blocking constraints: {', '.join(blocking_reasons)}."
    return text
