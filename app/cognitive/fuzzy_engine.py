"""Mamdani inference engine producing per-edge difficulty factors
(Design report Section 3.3, Tables 3.3-3.4).

``difficulty_factor(edge, profile, weather)``:

1. Extracts crisp inputs: slope (deg; cautious default when None), width
   (m; cautious default when None), surface score (0-10, 1/3/6/9
   good/fair/poor), rain exposure (0-1) and — crutch/elderly only —
   step count.
2. Runs the profile's cached Mamdani control system: min for AND and
   implication, max for aggregation, centroid defuzzification.
3. Clamps to [1.0, 3.0] (A* admissibility needs factor >= 1.0; 3.0 is
   the report's difficulty ceiling).

If no rule fires, a ``FuzzyInferenceError`` is raised — never a silent
fallback (a difficulty factor must always be a genuine inference result).

Rain is handled inside the fuzzy system as the exposure input (report
Section 3.3): exposure = 0 when clear; when raining,
max(1 - cover_level, 0.5 if slippery_when_wet) with cover_level
none=0, partial=0.5, full=1. There is no post-inference multiplier.

Each profile's control system is built once and cached. Weather only
changes the exposure input, not how the system is built, so both weather
states share it. Per Section 3.4, per-edge factors are additionally
memoised in a factor table keyed by profile, weather and crisp inputs.
"""

from __future__ import annotations

from typing import Any

from skfuzzy import control as ctrl

from app.cognitive.fuzzy_rules import build_rules
from app.cognitive.membership_functions import (
    build_variables,
    exposure_score,
    surface_score,
)
from app.cognitive.mobility_profiles import MobilityProfile, get_profile

#: Minimum / maximum difficulty factor (A* admissibility needs >= 1.0).
MIN_FACTOR = 1.0
MAX_FACTOR = 3.0

#: Cautious width assumed when width_m is None (report default: adequate).
DEFAULT_WIDTH_M = 1.2

#: Cautious step count assumed when stairs == "yes" but stair_count is None.
DEFAULT_STEP_COUNT = 12.0


class FuzzyInferenceError(RuntimeError):
    """Raised when Mamdani inference produces no output (no rule fired)."""


# Cache of profile_id -> ControlSystem, built on first use.
_CONTROL_SYSTEMS: dict[str, ctrl.ControlSystem] = {}

# Memoised factor table: (profile_id, weather, (slope, width, surface,
# exposure, steps)) -> factor, per profile and weather as in Section 3.4.
_FACTOR_TABLE: dict[tuple[Any, ...], float] = {}


def _get_control_system(profile: MobilityProfile) -> ctrl.ControlSystem:
    """Return the cached Mamdani control system for the profile."""
    key = profile.profile_id
    if key not in _CONTROL_SYSTEMS:
        fp = profile.fuzzy_params
        variables = build_variables(
            fp.slope_a,
            fp.slope_b,
            fp.width_w,
            with_steps=profile.has_steps_input,
        )
        rules = build_rules(variables)
        _CONTROL_SYSTEMS[key] = ctrl.ControlSystem(rules)
    return _CONTROL_SYSTEMS[key]


def _clamp(value: float) -> float:
    """Clamp a difficulty factor into [MIN_FACTOR, MAX_FACTOR]."""
    return max(MIN_FACTOR, min(MAX_FACTOR, value))


def _edge_crisp_inputs(
    edge: dict[str, Any], profile: MobilityProfile, weather: str
) -> tuple[float, float, float, float, float | None]:
    """Extract the crisp inputs for one edge and profile.

    Returns:
        (slope_deg, width_m, surface, exposure, steps) — steps is None
        unless the profile has the steps input.
    """
    fp = profile.fuzzy_params
    slope = edge.get("slope_deg")
    slope = float(slope) if slope is not None else fp.default_slope_deg
    width = edge.get("width_m")
    width = float(width) if width is not None else DEFAULT_WIDTH_M
    surface = surface_score(edge)
    exposure = exposure_score(edge, weather)
    steps = None
    if profile.has_steps_input:
        count = edge.get("stair_count")
        if count is not None:
            steps = float(count)
        elif edge.get("stairs") == "yes":
            steps = DEFAULT_STEP_COUNT
        else:
            steps = 0.0
    return slope, width, surface, exposure, steps


def _mamdani_difficulty(
    profile: MobilityProfile,
    slope_deg: float,
    width_m: float,
    surface: float,
    exposure: float,
    steps: float | None,
) -> float:
    """Run the control system; centroid defuzzification output.

    Raises:
        FuzzyInferenceError: If no rule fires or the output is empty.
    """
    sim = ctrl.ControlSystemSimulation(_get_control_system(profile))
    # Clamp crisp inputs strictly inside the shared universes so the edge
    # terms (whose shoulders end at the universe bounds) always keep a
    # nonzero membership — e.g. width 3.0 sits exactly on the "adequate"
    # trapezoid's shoulder endpoint where its membership is 0.
    try:
        sim.input["slope"] = min(max(slope_deg, 0.05), 29.9)
        sim.input["width"] = min(max(width_m, 0.31), 2.99)
        sim.input["surface"] = min(max(surface, 0.05), 9.99)
        sim.input["exposure"] = min(max(exposure, 0.01), 0.99)
        if steps is not None:
            sim.input["steps"] = min(max(steps, 0.0), 24.0)
    except ValueError as exc:
        # Raised by skfuzzy when the rule set cannot consume an input
        # (e.g. a control system with no rules at all).
        raise FuzzyInferenceError(
            f"Fuzzy system rejected inputs for {profile.profile_id}: "
            f"slope={slope_deg} width={width_m} surface={surface} "
            f"exposure={exposure} steps={steps}"
        ) from exc
    try:
        sim.compute()
    except ValueError as exc:
        raise FuzzyInferenceError(
            f"No rule fired for {profile.profile_id}: slope={slope_deg} "
            f"width={width_m} surface={surface} exposure={exposure} "
            f"steps={steps}"
        ) from exc
    if "difficulty" not in sim.output or sim.output["difficulty"] is None:
        raise FuzzyInferenceError(
            f"Empty defuzzification for {profile.profile_id}: "
            f"slope={slope_deg} width={width_m} surface={surface} "
            f"exposure={exposure} steps={steps}"
        )
    return float(sim.output["difficulty"])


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

    Raises:
        FuzzyInferenceError: If no fuzzy rule fires for the input
            combination (no silent fallback).
    """
    if not isinstance(profile, MobilityProfile):
        profile = get_profile(profile)

    inputs = _edge_crisp_inputs(edge, profile, weather)
    key = (profile.profile_id, weather, inputs)
    if key in _FACTOR_TABLE:
        return _FACTOR_TABLE[key]

    slope, width, surface, exposure, steps = inputs
    raw = _mamdani_difficulty(profile, slope, width, surface, exposure, steps)
    factor = round(_clamp(raw), 4)
    _FACTOR_TABLE[key] = factor
    return factor


def reset_cache() -> None:
    """Clear the control-system and factor-table caches (tests/reload)."""
    _CONTROL_SYSTEMS.clear()
    _FACTOR_TABLE.clear()
