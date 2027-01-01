# Evaluation protocol

Compares three systems on the surveyed graph in `data/processed/`:

1. **Distance-only Dijkstra**: shortest `distance_m`; only blocked paths and broken lifts are removed.
2. **Weighted baseline** (`weighted_baseline.py`): same hard rules, inputs and A* as the project engine, but the
   difficulty is an equal-weight linear sum instead of Mamdani fuzzy inference. It shows what fuzzy logic adds.
3. **Project engine** (`adapters/iars_adapter.py`): `app/cognitive/route_engine.recommend_route()` on a SQLite
   database built by `scripts/init_database.py`.

## Query sets
**Main set (design report section 6):** 5 origin-destination pairs x 4 profiles x 2 weather states = 40 queries at one
time within lift hours, from `queries/pairs_final.json`. The pairs are chosen where the shortest and the accessible
route are likely to differ, so state that in the report. Calibration pairs in the same file are used only for tuning and
`run_sensitivity.py`; the script refuses a pair that is in both lists.

**Second set (robustness):** without `--pairs`, `scripts/generate_queries.py` makes 32 standard queries
(4 profiles x 2 weather states x 4) from random entrance pairs of different buildings, fixed seed, half at 10:00 and
half at 20:00, **not filtered by route outcome** so the set is not tuned to flatter the system. Edge cases (identical endpoints, a pair unreachable
under a hard rule) are reported separately and are not in the 80% denominator.

## What is measured per query
| Metric | Definition |
|---|---|
| Barriers, design report | Hard violations plus difficult edges (fuzzy factor >= 2.0), counted separately, with their length in metres. Used for 6a and 6b. The factor comes from the engine itself. |
| Barriers, independent | Count on the route per [barrier_definition.json](barrier_definition.json) (stairs, uncut kerb, steep slope, narrow, rough surface, obstacle, closed, uncovered in rain), once per edge per type. Unknown attributes are not barriers and are counted separately. |
| Hard-rule violations | Edges on the recommended route that break R1-R8 or the wheelchair disputed-data rule. Must be 0. |
| Covered share | Distance-weighted cover of the route, reported for rain queries. |
| Search | A* against Dijkstra on the same usable edges and costs: cost must match; nodes expanded and time are reported. |
| Extra distance | `(recommended length - distance-only length) / distance-only length`. |
| Response time | Reading the graph from SQLite plus one engine call, median of 3 repeats, target < 2000 ms. The slowest first call is also reported because later calls use the engine's cache. HTTP and browser time are not included. |
| Explanation | Non-empty explanation text on every returned route. |
| No route | Reported, with whether a route that obeys the hard rules exists. |

## Criteria
`summary.md` shows the design report's acceptance criteria (Table 3) first, then the proposal's (2.2), which the design
report later revised. The design report criteria decide pass or fail; the proposal table is kept for traceability.

6a: difficult edges not above the distance-only route in every query. 6b: fewer barriers in >= 80% of the queries where
the shortest route has a barrier and a usable route with fewer barriers exists; excluded queries are reported.
6a can be missed when the shortest route breaks a hard rule: its stairs count as a hard violation, not as a difficult
edge, so the legal detour may contain more difficult edges. The summary counts these queries separately.
Criteria 4 and 5 and case E5 are manual checks on a device.

### Proposal 2.2
1 data completeness (every walkway; the survey plan's >= 95% target is shown next to it), 2 wheelchair no
stairs, 3 response time, 4 fewer barriers in >= 80% of queries, 5 extra distance <= 50%, 6 explanation on every
route, 7 SUS >= 68.

The summary shows criterion 4 two ways because the proposal's wording is ambiguous: strictly fewer barriers needs
the distance-only route to have a barrier in the first place. Pick one reading **before** the final run and say why.
Criterion 5 likewise separates queries where a hard rule forces the detour. Report a failed criterion as failed;
do not change seeds, weights or thresholds after seeing the results.

## Failure analysis
Every missed criterion is a row in `failure_analysis.csv` with a trace of both routes. Fill in one cause per row (survey
data error, hard rule, membership function or fuzzy rule, cost trade-off, no better route in the zone, software defect),
the evidence, the action and whether the result changed. Report results before and after any fix.
`run_failure_cases.py` covers cases E1-E8.

## Before the final run
1. Get Member 1's agreement on `barrier_definition.json`. The thresholds come from `mobility_profiles.py` and
   `tests/test_evaluation_engine.py` fails if the two differ. If Member 1 recalibrates, update this file too.
2. Run on `data/processed/`. Runs on `data/sample/` are labelled NOT EVIDENCE.
3. Commit and tag the configuration (`git tag eval-v1`) before the test queries run. `results.json` stores the commit and
   whether there were uncommitted changes.
4. Do not cite `evaluation/results/dev_runs/` (ignored by Git).

The commands are in [scripts/USAGE.md](../scripts/USAGE.md).

## Usability (SUS)
Session script, information sheet and consent form: [docs/evaluation/](../docs/evaluation/). Questionnaire:
[docs/evaluation/SUS_QUESTIONNAIRE.md](../docs/evaluation/SUS_QUESTIONNAIRE.md). Copy
`usability/sus_responses_template.csv` to `usability/sus_responses.csv` (ignored by Git), use anonymous ids
(P01...), score with `scripts/score_sus.py` and publish only the aggregate. Record task completion in the
`task1`-`task5` columns. At least 8 participants are needed; with fewer the result is indicative only.
