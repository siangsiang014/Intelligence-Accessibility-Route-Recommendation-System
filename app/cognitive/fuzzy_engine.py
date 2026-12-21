"""Mamdani inference engine producing per-edge difficulty factors (Issue #4).

``difficulty_factor(edge, profile, weather)``:

1. Extracts crisp inputs from the edge: slope (deg, defaulting to the
   profile's cautious default when None), width (m, defaulting to the
   "adequate" midpoint 1.2 m when None) and roughness (0-1, from the
   surface string / surface_score).
2. Runs the profile's cached Mamdani control system and defuzzifies the
   difficulty output with the centroid method.
3. Clamps to [1.0, 3.0] (the A* admissibility contract requires
   factor >= 1.0; 3.0 caps how strongly one segment can be penalised).
4. Applies the crisp rain rule *after* inference: when weather is
   "raining" and cover is absent ("no"), multiply by a profile-specific
   penalty; "partial"/"unknown" cover applies a smaller penalty; full
   cover ("yes") leaves the factor unchanged. The product is clamped
   back into [1.0, 3.0].

Each profile's skfuzzy ControlSystem is built once and cached in
``_CONTROL_SYSTEMS`` so repeated per-edge calls are cheap.
"""

from __future__ import annotations

from typing import Any

from skfuzzy import control as ctrl

from app.cognitive.membership_functions import (
    build_antecedents_and_consequent,
    surface_roughness,
)
from app.cognitive.fuzzy_rules import build_rule_base
from app.cognitive.mobility_profiles import MobilityProfile, get_profile

#: Minimum / maximum difficulty factor (A* admissibility needs >= 1.0).
MIN_FACTOR = 1.0
MAX_FACTOR = 3.0

#: Cautious width assumed when width_m is None (midpoint of "adequate").
DEFAULT_WIDTH_M = 1.2

# Cache of profile_id -> ControlSystem, built on first use.
_CONTROL_SYSTEMS: dict[str, ctrl.ControlSystem] = {}


def _get_control_system(profile: MobilityProfile) -> ctrl.ControlSystem:
    """Return the cached Mamdani control system for one profile."""
    if profile.profile_id not in _CONTROL_SYSTEMS:
        slope, width, roughness, difficulty = build_antecedents_and_consequent(
            profile.fuzzy_params
        )
        rules = build_rule_base(slope, width, roughness, difficulty)
        _CONTROL_SYSTEMS[profile.profile_id] = ctrl.ControlSystem(rules)
    return _CONTROL_SYSTEMS[profile.profile_id]


def _mamdani_difficulty(
    profile: MobilityProfile, slope_deg: float, width_m: float, roughness: float
) -> float:
    """Run the profile's control system; centroid defuzzification output.

    Falls back to the input-independent midpoint 2.0 when defuzzification
    produces no output (skfuzzy raises ValueError, or leaves the output
    dict empty when no rule fired — e.g. inputs fell between MFs); the
    caller clamps the result into [1.0, 3.0].
    """
    sim = ctrl.ControlSystemSimulation(_get_control_system(profile))
    # Clamp crisp inputs strictly inside the shared universes so the edge
    # terms (which plateau at the universe bounds) always keep a nonzero
    # membership — e.g. width 3.0 sits exactly on the "wide" trapezoid's
    # descending shoulder endpoint.
    slope_deg = min(max(slope_deg, 0.05), 29.9)
    width_m = min(max(width_m, 0.31), 2.99)
    roughness = min(max(roughness, 0.01), 0.99)
    sim.input["slope"] = slope_deg
    sim.input["width"] = width_m
    sim.input["roughness"] = roughness
    try:
        sim.compute()
    except ValueError:
        return 2.0
    if "difficulty" not in sim.output:
        return 2.0
    return float(sim.output["difficulty"])


def _clamp(value: float) -> float:
    """Clamp a difficulty factor into [MIN_FACTOR, MAX_FACTOR]."""
    return max(MIN_FACTOR, min(MAX_FACTOR, value))


def _rain_multiplier(edge: dict[str, Any], profile: MobilityProfile, weather: str) -> float:
    """Post-inference rain multiplier for the edge (1.0 when not raining)."""
    if weather != "raining":
        return 1.0
    covered = str(edge.get("covered", "unknown")).strip().lower()
    if covered == "yes":
        return 1.0
    if covered in ("partial", "unknown"):
        return profile.fuzzy_params.rain_penalty_partial_cover
    return profile.fuzzy_params.rain_penalty_no_cover


def difficulty_factor(
    edge: dict[str, Any], profile: str | MobilityProfile, weather: str = "clear"
) -> float:
    """Compute the difficulty factor of an edge for a profile.

    Args:
        edge: Edge dict as returned by repository.list_edges.
        profile: Profile id or MobilityProfile instance.
        weather: "clear" | "raining".

    Returns:
        Difficulty factor in [1.0, 3.0]: the edge's A* cost is
        ``distance_m * difficulty_factor``.
    """
    if not isinstance(profile, MobilityProfile):
        profile = get_profile(profile)

    params = profile.fuzzy_params
    slope_deg = edge.get("slope_deg")
    slope_deg = (
        float(slope_deg) if slope_deg is not None else params.default_slope_deg
    )
    width_m = edge.get("width_m")
    width_m = float(width_m) if width_m is not None else DEFAULT_WIDTH_M

    raw = _mamdani_difficulty(profile, slope_deg, width_m, surface_roughness(edge))
    factor = _clamp(raw) * _rain_multiplier(edge, profile, weather)
    return round(_clamp(factor), 4)


def reset_cache() -> None:
    """Clear the control-system cache (used by tests and hot-reload)."""
    _CONTROL_SYSTEMS.clear()
