"""Membership functions for the Mamdani difficulty engine (Issue #4).

Builds per-profile scikit-fuzzy Antecedents/Consequents from the breakpoints
stored in ``mobility_profiles.FuzzyParams``:

* slope (deg): flat / moderate / steep
* width (m):   narrow / adequate / wide
* surface:     smooth / rough on a 0-1 roughness score
* difficulty:  easy / moderate / hard on [1.0, 3.0]

The "steep" slope MF starts lower for wheelchair (5 deg) and stroller
(6 deg) than for pedestrian (10 deg), so the same physical slope is judged
steeper for the more constrained profiles. All numeric breakpoints are
initial assumptions to be calibrated with survey data (docs/fuzzy_design.md).
"""

from __future__ import annotations

from typing import Any

import numpy as np
import skfuzzy as fuzz
from skfuzzy import control as ctrl

from app.cognitive.mobility_profiles import FuzzyParams

# Shared universes (resolution 0.1 / 0.01 keeps centroid accuracy good and
# build time low).
SLOPE_UNIVERSE = np.arange(0.0, 30.01, 0.1)
WIDTH_UNIVERSE = np.arange(0.3, 3.001, 0.01)
ROUGHNESS_UNIVERSE = np.arange(0.0, 1.0001, 0.01)
DIFFICULTY_UNIVERSE = np.arange(1.0, 3.0001, 0.01)

#: Converts surface enum strings (schema) to a 0-1 roughness score.
SURFACE_TO_ROUGHNESS: dict[str, float] = {
    "smooth_paved": 0.1,
    "tiles": 0.3,
    "rough_paved": 0.6,
    "gravel": 0.9,
    "grass": 0.9,
    "dirt": 0.9,
    "unknown": 0.5,
}

#: surface_score (0-10) is scaled by this to land in the 0-1 roughness range.
SURFACE_SCORE_TO_ROUGHNESS_SCALE = 10.0


def surface_roughness(edge: dict[str, Any]) -> float:
    """Map an edge's surface information to a 0-1 roughness score.

    Prefers the explicit ``surface`` enum; falls back to scaling
    ``surface_score`` (0-10) when the enum is missing or unrecognised.
    Missing everything yields the cautious midpoint 0.5.
    """
    surface = str(edge.get("surface", "unknown")).strip().lower()
    if surface in SURFACE_TO_ROUGHNESS:
        return SURFACE_TO_ROUGHNESS[surface]
    score = edge.get("surface_score")
    if score is not None:
        try:
            return max(
                0.0, min(1.0, float(score) / SURFACE_SCORE_TO_ROUGHNESS_SCALE)
            )
        except (TypeError, ValueError):
            pass
    return SURFACE_TO_ROUGHNESS["unknown"]


def _set_mf(universe: np.ndarray, label: str, params: tuple[float, ...]):
    """Return (label, membership function array) for trimf/trapmf params."""
    if len(params) == 3:
        return label, fuzz.trimf(universe, list(params))
    return label, fuzz.trapmf(universe, list(params))


def build_antecedents_and_consequent(
    params: FuzzyParams,
) -> tuple[ctrl.Antecedent, ctrl.Antecedent, ctrl.Antecedent, ctrl.Consequent]:
    """Build slope, width, roughness antecedents and difficulty consequent.

    One fuzzy term per label is attached to each variable using the
    profile's FuzzyParams breakpoints; 3-tuples become triangular MFs,
    4-tuples trapezoidal.

    Returns:
        (slope, width, roughness, difficulty) with terms attached, ready
        for fuzzy_rules.build_rule_base.
    """
    slope = ctrl.Antecedent(SLOPE_UNIVERSE, "slope")
    width = ctrl.Antecedent(WIDTH_UNIVERSE, "width")
    roughness = ctrl.Antecedent(ROUGHNESS_UNIVERSE, "roughness")
    difficulty = ctrl.Consequent(DIFFICULTY_UNIVERSE, "difficulty")

    for variable, term_params in (
        (slope, params.slope),
        (width, params.width),
        (roughness, params.surface),
        (difficulty, params.difficulty),
    ):
        for label, mf_params in term_params.items():
            label_name, mf_values = _set_mf(
                variable.universe, label, mf_params
            )
            variable[label_name] = mf_values

    return slope, width, roughness, difficulty
