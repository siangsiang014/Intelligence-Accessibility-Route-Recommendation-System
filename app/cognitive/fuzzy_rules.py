"""Mamdani rule base F1-F12 (Design report Table 3.4, verbatim).

One rule per line in ``build_rules``, exactly as specified:

F1  flat ∧ good ∧ adequate ∧ exposure low ∧ stairs none -> easy
F2  moderate ∧ adequate ∧ surface not poor -> moderate
F3  steep -> hard
F4  steep ∧ poor -> very hard
F5  narrow -> hard
F6  poor -> hard
F7  exposure high ∧ fair -> hard
F8  exposure high ∧ steep -> very hard
F9  stairs few -> hard
F10 stairs many -> very hard
F11 flat ∧ fair ∧ adequate ∧ stairs none -> moderate
F12 exposure high ∧ good ∧ flat ∧ adequate ∧ stairs none -> moderate

For profiles without the steps input (all but crutch/elderly), the
"stairs is none" condition is skipped and F9/F10 do not exist.

Inference is min for AND and implication, max for aggregation, centroid
defuzzification; if no rule fires the engine raises (no silent fallback)
— the totality of this rule base is proven by a grid sweep test.
"""

from __future__ import annotations

from skfuzzy import control as ctrl

#: One-line human-readable form of each rule, same order as build_rules().
RULE_NAMES: tuple[str, ...] = (
    "F1  IF slope is flat AND surface is good AND width is adequate AND exposure is low AND stairs is none THEN difficulty is easy",
    "F2  IF slope is moderate AND width is adequate AND surface is not poor THEN difficulty is moderate",
    "F3  IF slope is steep THEN difficulty is hard",
    "F4  IF slope is steep AND surface is poor THEN difficulty is very hard",
    "F5  IF width is narrow THEN difficulty is hard",
    "F6  IF surface is poor THEN difficulty is hard",
    "F7  IF exposure is high AND surface is fair THEN difficulty is hard",
    "F8  IF exposure is high AND slope is steep THEN difficulty is very hard",
    "F9  IF stairs is few THEN difficulty is hard",
    "F10 IF stairs is many THEN difficulty is very hard",
    "F11 IF slope is flat AND surface is fair AND width is adequate AND stairs is none THEN difficulty is moderate",
    "F12 IF exposure is high AND surface is good AND slope is flat AND width is adequate AND stairs is none THEN difficulty is moderate",
)

#: Human-readable F1-F12 listing (report Table 3.4).
RULES_DOC: str = "\n".join(RULE_NAMES)


def build_rules(variables: dict) -> list[ctrl.Rule]:
    """Construct the F1-F12 rule list for one profile's variables.

    Args:
        variables: Output of membership_functions.build_variables —
            slope/width/surface/exposure (+ steps for crutch) antecedents
            and the difficulty consequent.

    Returns:
        List of 12 skfuzzy rules in F1-F12 order for profiles with the
        steps input; F9/F10 are omitted for profiles without it.
    """
    slope = variables["slope"]
    width = variables["width"]
    surface = variables["surface"]
    exposure = variables["exposure"]
    difficulty = variables["difficulty"]
    steps = variables.get("steps")

    def _stairs_none(antecedent):
        """AND with "stairs is none"; skipped without the steps input."""
        if steps is None:
            return antecedent
        return antecedent & steps["none"]

    rules = [
        # F1
        ctrl.Rule(_stairs_none(slope["flat"] & surface["good"] & width["adequate"] & exposure["low"]), difficulty["easy"]),
        # F2 (surface is not poor)
        ctrl.Rule(slope["moderate"] & width["adequate"] & ~surface["poor"], difficulty["moderate"]),
        # F3
        ctrl.Rule(slope["steep"], difficulty["hard"]),
        # F4
        ctrl.Rule(slope["steep"] & surface["poor"], difficulty["very_hard"]),
        # F5
        ctrl.Rule(width["narrow"], difficulty["hard"]),
        # F6
        ctrl.Rule(surface["poor"], difficulty["hard"]),
        # F7
        ctrl.Rule(exposure["high"] & surface["fair"], difficulty["hard"]),
        # F8
        ctrl.Rule(exposure["high"] & slope["steep"], difficulty["very_hard"]),
        # F9 (crutch/elderly only)
        ctrl.Rule(steps["few"], difficulty["hard"]) if steps is not None else None,
        # F10 (crutch/elderly only)
        ctrl.Rule(steps["many"], difficulty["very_hard"]) if steps is not None else None,
        # F11
        ctrl.Rule(_stairs_none(slope["flat"] & surface["fair"] & width["adequate"]), difficulty["moderate"]),
        # F12
        ctrl.Rule(_stairs_none(exposure["high"] & surface["good"] & slope["flat"] & width["adequate"]), difficulty["moderate"]),
    ]
    return [r for r in rules if r is not None]
