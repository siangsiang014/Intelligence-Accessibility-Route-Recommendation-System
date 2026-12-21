"""Mamdani rule base F1-F12 (Design report Table 3.4).

One rule per line in ``build_rules``. Rule design:

* Rules act as difficulty contributions combined by max aggregation.
  Moderate rules carry extra antecedent conditions (e.g. F5 requires a
  flat slope) so they never fire alongside the hard/very-hard rules on
  the same segment — a moderate rule can never pull the centroid of a
  hard segment down (the F12 guarantee).
* The single-condition rules (F2 slope moderate, F3 slope steep, F6
  surface poor, F11 surface fair) guarantee every input combination
  fires at least one rule, so inference is total and never silently
  falls back.
* For profiles without the steps input (all but crutch/elderly), the
  "steps is none" condition in F1 is skipped, exactly as the report
  prescribes; F9/F10 exist only for crutch/elderly.

All numeric thresholds are initial assumptions to be calibrated with
survey data (docs/fuzzy_design.md).
"""

from __future__ import annotations

from skfuzzy import control as ctrl

#: One-line human-readable form of each rule, same order as build_rules().
RULE_NAMES: tuple[str, ...] = (
    "F1  IF slope is flat AND width is adequate AND surface is good AND exposure is low [AND steps is none] THEN difficulty is easy",
    "F2  IF slope is moderate                      THEN difficulty is moderate",
    "F3  IF slope is steep                         THEN difficulty is hard",
    "F4  IF slope is steep AND surface is poor     THEN difficulty is very_hard",
    "F5  IF slope is flat AND width is narrow      THEN difficulty is moderate",
    "F6  IF surface is poor                        THEN difficulty is hard",
    "F7  IF exposure is high AND surface is fair   THEN difficulty is hard",
    "F8  IF exposure is high AND slope is steep    THEN difficulty is very_hard",
    "F9  IF steps is few (crutch/elderly only)     THEN difficulty is moderate",
    "F10 IF steps is many (crutch/elderly only)    THEN difficulty is hard",
    "F11 IF surface is fair                        THEN difficulty is moderate",
    "F12 IF exposure is high AND surface is good AND slope is flat THEN difficulty is moderate",
)

#: Human-readable F1-F12 listing (report Table 3.4 semantics).
RULES_DOC: str = "\n".join(RULE_NAMES)


def build_rules(variables: dict) -> list[ctrl.Rule]:
    """Construct the F1-F12 rule list for one profile's variables.

    Args:
        variables: Output of membership_functions.build_variables —
            slope/width/surface/exposure (+ steps for crutch) antecedents
            and the difficulty consequent.

    Returns:
        List of 12 skfuzzy rules in F1-F12 order (F9/F10 only for
        profiles with the steps input).
    """
    slope = variables["slope"]
    width = variables["width"]
    surface = variables["surface"]
    exposure = variables["exposure"]
    difficulty = variables["difficulty"]
    steps = variables.get("steps")

    def _no_steps(antecedent):
        """AND with "steps is none" for profiles that have the input.

        Only the easy baseline F1 requires step-freedom; every other
        rule is step-independent so a steep/rough/wet segment scores
        the same for crutch as for the step-free profiles (its stairs
        are captured separately by F9/F10).
        """
        if steps is None:
            return antecedent
        return antecedent & steps["none"]

    rules = [
        # F1: flat, adequate, good, dry [step-free] -> easy
        ctrl.Rule(_no_steps(slope["flat"] & width["adequate"] & surface["good"] & exposure["low"]), difficulty["easy"]),
        # F2: moderate slope -> moderate
        ctrl.Rule(slope["moderate"], difficulty["moderate"]),
        # F3: steep slope -> hard
        ctrl.Rule(slope["steep"], difficulty["hard"]),
        # F4: steep and poor surface -> very hard
        ctrl.Rule(slope["steep"] & surface["poor"], difficulty["very_hard"]),
        # F5: flat but narrow -> moderate
        ctrl.Rule(slope["flat"] & width["narrow"], difficulty["moderate"]),
        # F6: poor surface -> hard
        ctrl.Rule(surface["poor"], difficulty["hard"]),
        # F7: high exposure and fair surface -> hard
        ctrl.Rule(exposure["high"] & surface["fair"], difficulty["hard"]),
        # F8: high exposure and steep -> very hard
        ctrl.Rule(exposure["high"] & slope["steep"], difficulty["very_hard"]),
        # F9: few steps -> moderate (crutch/elderly only)
        ctrl.Rule(steps["few"], difficulty["moderate"]) if steps is not None else None,
        # F10: many steps -> hard (crutch/elderly only)
        ctrl.Rule(steps["many"], difficulty["hard"]) if steps is not None else None,
        # F11: fair surface -> moderate
        ctrl.Rule(surface["fair"], difficulty["moderate"]),
        # F12: high exposure on an otherwise easy segment -> moderate
        ctrl.Rule(exposure["high"] & surface["good"] & slope["flat"], difficulty["moderate"]),
    ]
    return [r for r in rules if r is not None]
