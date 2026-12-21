"""Mamdani rule base for the difficulty factor (Issue #4).

Twelve readable IF-THEN rules over three antecedents (slope, width,
roughness) and one consequent (difficulty in [1.0, 3.0]). The rule set
is shared across profiles; what changes per profile are the membership
function breakpoints (wheelchair/stroller judge "steep" at lower slopes
than pedestrian) and the post-inference rain penalty.

Design rationale: difficulty factors are multipliers on edge distance,
so the rule set is anchored to an easy baseline (1.0). A single adverse
input pushes the output to "moderate", two adverse inputs together
reach "hard". All thresholds are initial assumptions to be calibrated
with survey data (docs/fuzzy_design.md).
"""

from __future__ import annotations

from skfuzzy import control as ctrl

from app.cognitive.membership_functions import (
    build_antecedents_and_consequent,
)

#: Human-readable one-line summary of every rule, kept next to the code so
#: docs and tests can list them without introspecting skfuzzy objects.
RULE_NAMES: tuple[str, ...] = (
    "F1  IF slope is flat AND width is wide AND roughness is smooth THEN difficulty is easy",
    "F2  IF slope is flat AND width is narrow                        THEN difficulty is moderate",
    "F3  IF slope is steep                                           THEN difficulty is hard",
    "F4  IF slope is steep AND width is narrow                       THEN difficulty is hard",
    "F5  IF slope is steep AND roughness is rough                    THEN difficulty is hard",
    "F6  IF width is narrow AND roughness is rough                   THEN difficulty is hard",
    "F7  IF slope is moderate                                        THEN difficulty is moderate",
    "F8  IF slope is moderate AND roughness is rough                 THEN difficulty is hard",
    "F9  IF slope is moderate AND width is wide                      THEN difficulty is moderate",
    "F10 IF width is narrow                                          THEN difficulty is moderate",
    "F11 IF roughness is rough                                       THEN difficulty is moderate",
    "F12 IF slope is flat AND width is adequate                      THEN difficulty is easy",
)


def build_rule_base(
    slope: ctrl.Antecedent,
    width: ctrl.Antecedent,
    roughness: ctrl.Antecedent,
    difficulty: ctrl.Consequent,
) -> list[ctrl.Rule]:
    """Construct the shared Mamdani rule list for one profile's variables.

    Args:
        slope, width, roughness: antecedents with terms attached.
        difficulty: consequent with easy/moderate/hard terms.

    Returns:
        List of 12 skfuzzy control rules, one per rule in RULE_NAMES
        (same order, so index i of RULE_NAMES describes rule i).
    """
    return [
        # F1: flat, wide and smooth -> easy
        ctrl.Rule(slope["flat"] & width["wide"] & roughness["smooth"], difficulty["easy"]),
        # F2: flat but narrow -> moderate
        ctrl.Rule(slope["flat"] & width["narrow"], difficulty["moderate"]),
        # F3: steep alone -> hard
        ctrl.Rule(slope["steep"], difficulty["hard"]),
        # F4: steep and narrow -> hard
        ctrl.Rule(slope["steep"] & width["narrow"], difficulty["hard"]),
        # F5: steep and rough -> hard
        ctrl.Rule(slope["steep"] & roughness["rough"], difficulty["hard"]),
        # F6: narrow and rough -> hard
        ctrl.Rule(width["narrow"] & roughness["rough"], difficulty["hard"]),
        # F7: moderate slope alone -> moderate
        ctrl.Rule(slope["moderate"], difficulty["moderate"]),
        # F8: moderate slope and rough -> hard
        ctrl.Rule(slope["moderate"] & roughness["rough"], difficulty["hard"]),
        # F9: moderate slope and wide -> moderate
        ctrl.Rule(slope["moderate"] & width["wide"], difficulty["moderate"]),
        # F10: narrow alone -> moderate
        ctrl.Rule(width["narrow"], difficulty["moderate"]),
        # F11: rough alone -> moderate
        ctrl.Rule(roughness["rough"], difficulty["moderate"]),
        # F12: flat and adequate width -> easy
        ctrl.Rule(slope["flat"] & width["adequate"], difficulty["easy"]),
    ]
