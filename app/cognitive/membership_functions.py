"""Membership functions for the Mamdani difficulty engine (Design report
Tables 3.3 and 3.4).

Antecedents:
* slope (deg): flat / moderate / steep, parameterised per profile by
  Table 3.3's slope_a (difficulty starts) and slope_b (very difficult).
* width (m): narrow / adequate, split at the profile's width_w.
* surface: good / fair / poor from the report's 1/3/6/9 surface scores.
* exposure (0-1): low / high, computed in fuzzy_engine (max(1-cover,
  0.5 if slippery when wet) when raining, else 0).
* steps: none / few / many — crutch/elderly profile only.

Consequent:
* difficulty (1-3): easy / moderate / hard / very hard.

All numeric thresholds are initial assumptions to be calibrated with
survey data (docs/fuzzy_design.md).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

#: MF breakpoints per variable label and term, recorded by _term for
#: tests that sweep the exact breakpoint grid.
VARIABLE_BREAKPOINTS: dict[str, dict[str, tuple[float, ...]]] = {}

# Report Section 3.3: surface scores 1/3/6/9 (good/fair/poor).
SURFACE_SCORE_GOOD = 1.0
SURFACE_SCORE_FAIR = 3.0
SURFACE_SCORE_POOR = 6.0
SURFACE_SCORE_VERY_POOR = 9.0

# Shared universes.
SLOPE_UNIVERSE = np.arange(0.0, 30.01, 0.1)
WIDTH_UNIVERSE = np.arange(0.3, 3.001, 0.01)
SURFACE_UNIVERSE = np.arange(0.0, 10.001, 0.1)
EXPOSURE_UNIVERSE = np.arange(0.0, 1.0001, 0.01)
STEPS_UNIVERSE = np.arange(0.0, 25.01, 1.0)
DIFFICULTY_UNIVERSE = np.arange(1.0, 3.0001, 0.01)

#: surface enum -> report surface score (1/3/6/9).
SURFACE_TO_SCORE: dict[str, float] = {
    "smooth_paved": 1.0,
    "tiles": 3.0,
    "rough_paved": 6.0,
    "gravel": 9.0,
    "grass": 9.0,
    "dirt": 9.0,
}


def surface_score(edge: dict[str, Any]) -> float:
    """Map an edge's surface information to the report's 0-10 score.

    Prefers an explicit ``surface_score``; falls back to the surface enum
    mapping. Missing or unrecognised values yield the cautious midpoint
    3.0 (fair) — never assumed good, never assumed poor.
    """
    raw = edge.get("surface_score")
    if raw is not None:
        try:
            return max(0.0, min(10.0, float(raw)))
        except (TypeError, ValueError):
            pass
    surface = str(edge.get("surface", "unknown")).strip().lower()
    if surface in SURFACE_TO_SCORE:
        return SURFACE_TO_SCORE[surface]
    return SURFACE_SCORE_FAIR


def exposure_score(edge: dict[str, Any], weather: str) -> float:
    """Report Section 3.3 rain exposure in [0, 1].

    Exposure = 0 when not raining. When raining:
    max(1 - cover_level, 0.5 if slippery_when_wet == "yes"),
    with cover_level none=0, partial=0.5, full=1.
    """
    if weather != "raining":
        return 0.0
    covered = str(edge.get("covered", "unknown")).strip().lower()
    if covered == "yes":
        cover_level = 1.0
    elif covered == "partial":
        cover_level = 0.5
    else:  # "no" or "unknown"
        cover_level = 0.0
    slippery = (
        0.5 if str(edge.get("slippery_when_wet", "unknown")).strip().lower() == "yes" else 0.0
    )
    return max(1.0 - cover_level, slippery)


def _term(variable, label: str, params: tuple[float, ...]):
    """Attach a trimf (3 params) or trapmf (4 params) term to a variable.

    The trimf/trapmf breakpoints are also recorded in
    ``VARIABLE_BREAKPOINTS[variable.label][label]`` so tests can sweep
    exactly the MF breakpoints (plus midpoints) without re-deriving them
    from the sampled membership arrays.
    """
    if len(params) == 3:
        variable[label] = fuzz.trimf(variable.universe, list(params))
    else:
        variable[label] = fuzz.trapmf(variable.universe, list(params))
    VARIABLE_BREAKPOINTS.setdefault(variable.label, {})[label] = tuple(params)


def build_variables(
    slope_a: float,
    slope_b: float,
    width_w: float,
    *,
    with_steps: bool = False,
) -> dict[str, Any]:
    """Build the antecedents and consequent for one profile.

    Args:
        slope_a: Table 3.3 slope where difficulty starts (deg).
        slope_b: Table 3.3 slope that is very difficult (deg).
        width_w: Table 3.3 narrow-width limit (m).
        with_steps: Include the steps antecedent (crutch/elderly only).

    Returns:
        Dict with keys "slope", "width", "surface", "exposure", optionally
        "steps", and "difficulty", each a fuzzy variable with terms.
    """
    # Adjacent MFs overlap so every crisp input keeps nonzero membership
    # (a gap between supports would leave no rule firing).
    slope_mid = (slope_a + slope_b) / 2.0
    slope = ctrl.Antecedent(SLOPE_UNIVERSE, "slope")
    _term(slope, "flat", (0.0, 0.0, slope_a, slope_mid))
    _term(slope, "moderate", (slope_a, slope_mid, slope_b))
    _term(slope, "steep", (slope_mid, slope_b, 30.0, 30.0))

    # Width: w is the narrow limit — below w is narrow, above w adequate.
    # The two MFs cross within a small overlap band just above w so every
    # width keeps nonzero membership; the adequate shoulder extends past
    # the universe max so float overshoot never zeroes it at the edge.
    width_overlap = 0.1
    width = ctrl.Antecedent(WIDTH_UNIVERSE, "width")
    _term(width, "narrow", (0.3, 0.3, width_w, width_w + width_overlap))
    _term(width, "adequate", (width_w, width_w + width_overlap, 3.2, 3.2))

    surface = ctrl.Antecedent(SURFACE_UNIVERSE, "surface")
    _term(surface, "good", (0.0, 0.0, 3.0))
    _term(surface, "fair", (2.0, 4.0, 6.0))
    _term(surface, "poor", (5.0, 7.0, 10.0, 10.0))

    exposure = ctrl.Antecedent(EXPOSURE_UNIVERSE, "exposure")
    _term(exposure, "low", (0.0, 0.0, 0.5))
    _term(exposure, "high", (0.3, 0.7, 1.0, 1.0))

    variables: dict[str, Any] = {
        "slope": slope,
        "width": width,
        "surface": surface,
        "exposure": exposure,
    }

    if with_steps:
        steps = ctrl.Antecedent(STEPS_UNIVERSE, "steps")
        _term(steps, "none", (0.0, 0.0, 2.0))
        _term(steps, "few", (1.0, 5.0, 8.0))
        _term(steps, "many", (6.0, 12.0, 25.0, 25.0))
        variables["steps"] = steps

    difficulty = ctrl.Consequent(DIFFICULTY_UNIVERSE, "difficulty")
    _term(difficulty, "easy", (1.0, 1.0, 1.6))
    _term(difficulty, "moderate", (1.5, 2.0, 2.5))
    _term(difficulty, "hard", (2.3, 2.7, 3.0, 3.0))
    # "very hard" begins where "hard" plateaus so a very hard segment is
    # never defuzzified below the hard term's centre.
    _term(difficulty, "very_hard", (2.7, 3.0, 3.0, 3.0))
    variables["difficulty"] = difficulty

    return variables
