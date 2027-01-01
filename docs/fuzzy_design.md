# Fuzzy design (Mamdani difficulty engine)

Implemented in `app/cognitive/membership_functions.py`,
`app/cognitive/fuzzy_rules.py` and `app/cognitive/fuzzy_engine.py`,
following the Design report Sections 3.3–3.4 (Tables 3.3 and 3.4).
**All numeric thresholds are initial assumptions to be calibrated with
survey data.**

## Inputs and terms

| Input | Universe | Terms | Notes |
|-------|----------|-------|-------|
| slope (deg) | 0–30 | flat / moderate / steep | Parameterised per profile by Table 3.3 (a, b). |
| width (m) | 0.3–3.0 | narrow / adequate | Parameterised per profile by Table 3.3 (w). |
| surface (score 0–10) | 0–10 | good / fair / poor | Report scores 1 / 3 / 6 / 9. |
| exposure (0–1) | 0–1 | low / high | Rain exposure, computed per edge (below). |
| steps (count) | 0–25 | none / few / many | Crutch/elderly profile only. |

Crisp input extraction per edge:

- slope: `slope_deg`, or the profile's cautious default (4–6°) when None.
- width: `width_m`, or the cautious default 1.2 m when None.
- surface: `surface_score` if present, else the surface-enum mapping
  (smooth_paved 1, tiles 3, rough_paved 6, gravel/grass/dirt 9);
  unknown → 3 (fair), never assumed good.
- steps: `stair_count`. When it is None, the cautious default of 12 steps
  (`DEFAULT_STEP_COUNT`, fully "many") if `stairs` is `"yes"`, otherwise 0.

## Membership function parameters (Design report Table 3.3)

| Profile | slope_a | slope_b | width_w | default slope |
|---------|---------|---------|---------|---------------|
| wheelchair | 3 | 5 | 0.9 | 4° |
| crutch/elderly | 4 | 8 | 0.8 | 5° |
| stroller | 5 | 8 | 0.7 | 5° |
| pedestrian | 8 | 15 | 0.5 | 6° |

- Slope MFs (per profile): `flat = trap(0, 0, a, (a+b)/2)`,
  `moderate = tri(a, (a+b)/2, b)`, `steep = trap((a+b)/2, b, 30, 30)`.
- Width MFs: `narrow = trap(0.3, 0.3, w, w+0.1)`,
  `adequate = trap(w, w+0.1, 3.2, 3.2)` (the 3.2 shoulder extends past
  the universe max so the sampled membership never collapses to 0 at the
  edge — see coverage bugs below).
- Surface MFs: `good = tri(0, 0, 3)`, `fair = tri(2, 4, 6)`,
  `poor = trap(5, 7, 10, 10)`.
- Exposure MFs: `low = tri(0, 0, 0.5)`, `high = trap(0.3, 0.7, 1, 1)`.
- Steps MFs (crutch only): `none = tri(0, 0, 2)`, `few = tri(1, 5, 8)`,
  `many = trap(6, 12, 25, 25)`.
- Output MFs (shared): `easy = tri(1, 1, 1.6)`,
  `moderate = tri(1.5, 2, 2.5)`, `hard = trap(2.3, 2.7, 3, 3)`,
  `very_hard = trap(2.7, 3, 3, 3)`.

The "steep" slope term starts at `(a+b)/2` — lower for wheelchair (4°)
and stroller (6.5°) than for pedestrian (11.5°) — so the same physical
slope is judged steeper by the more constrained profiles.

## Rules F1–F12 (Design report Table 3.4, verbatim)

```
F1  slope is flat AND surface is good AND width is adequate AND exposure is low AND stairs is none → easy
F2  slope is moderate AND width is adequate AND surface is not poor → moderate
F3  slope is steep → hard
F4  slope is steep AND surface is poor → very hard
F5  width is narrow → hard
F6  surface is poor → hard
F7  exposure is high AND surface is fair → hard
F8  exposure is high AND slope is steep → very hard
F9  stairs is few → hard
F10 stairs is many → very hard
F11 slope is flat AND surface is fair AND width is adequate AND stairs is none → moderate
F12 exposure is high AND surface is good AND slope is flat AND width is adequate AND stairs is none → moderate
```

For profiles without the steps input (all but crutch/elderly), the
"stairs is none" condition is skipped and F9/F10 do not exist. F2's
"surface is not poor" is a fuzzy NOT (1 − µ_poor).

## Inference

- **min** for AND and for rule implication (Mamdani).
- **max** for rule aggregation.
- **centroid** defuzzification.
- Output clamped to **[1.0, 3.0]**.

Each profile's control system is built once and cached
(`fuzzy_engine._CONTROL_SYSTEMS`). Weather only changes the exposure input
value, not how the system is built, so both weather states share it.
Per-edge factors are memoised in a factor table keyed by profile, weather
and the crisp input tuple (Design report Section 3.4).

## Rain exposure

Exposure is a fuzzy **input**, not a post-inference multiplier:

- Exposure = 0 when weather is clear.
- When raining: `max(1 − cover_level, 0.5 if slippery_when_wet == "yes")`
  with cover_level full = 1, partial = 0.5, none/unknown = 0.

## Output range and A* admissibility

The difficulty factor multiplies the edge distance in A*
(`cost = distance_m × factor`), so:

1. Every factor is ≥ 1.0 → edge cost is at least the physical distance.
2. Edge distances in the database are ≥ the straight-line (Haversine)
   distance between endpoints (enforced by the importer's
   `validate_edge_distance`).
3. Therefore the straight-line heuristic `h(n)` never overestimates the
   true remaining cost — the heuristic is admissible and consistent, and
   A* is optimal. The 3.0 ceiling caps how strongly one segment can be
   penalised.

## "Raise if no rule fires" and the grid-sweep test

If inference produces no output, `fuzzy_engine` raises
`FuzzyInferenceError` — there is no silent fallback, so a difficulty
factor is always a genuine inference result. To prove the rule base is
total, `tests/test_fuzzy_engine.py` contains a grid sweep that:

- computes each rule's firing strength directly from the membership
  functions (min for AND) with numpy — no full inference per point;
- sweeps the MF breakpoints plus midpoints between them (recorded in
  `membership_functions.VARIABLE_BREAKPOINTS`), so every region of
  every input domain is covered with a few thousand points;
- asserts the max firing strength over all rules is > 0 for every
  profile (weather is irrelevant to rule coverage: exposure 0 is inside
  the swept domain).

The sweep found two genuine MF coverage bugs, both fixed:

1. **Width "adequate" shoulder at the universe edge.** The trapezoid
   ended exactly at the universe maximum (3.0 m), where float
   overshoot in the sampled membership array produced 0 — a width of
   2.99 m had full membership but 3.0 m had none, so no rule fired.
   Fixed by extending the shoulder to 3.2 (the universe clips it).
2. **Steps MF gap at exactly 1 step.** `none` ended at 1.0 while `few`
   began at 1.0, leaving both at 0 membership for a 1-step edge — no
   rule fired for crutch. Fixed by overlapping the terms
   (`none = (0, 0, 2)`, `few = (1, 5, 8)`).

The engine additionally clamps crisp inputs strictly inside the
universes, since shoulder endpoints at the exact universe bounds have
zero membership by construction.
