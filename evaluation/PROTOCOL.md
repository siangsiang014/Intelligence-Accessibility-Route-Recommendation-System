# Evaluation protocol

Compares the accessibility-aware recommender (A* with rules and fuzzy cost) against the
distance-only Dijkstra baseline, on the surveyed graph in `data/processed/`.

## Query set
`scripts/generate_queries.py` makes 32 standard queries (4 profiles x 2 weather states x 4) from random
entrance pairs of different buildings, fixed seed, **not filtered by route outcome** so the set is not
tuned to flatter the system. Edge cases (identical endpoints, a pair unreachable under a hard
constraint) are reported separately and are not in the 80% denominator.

## What is measured per query
| Metric | Definition |
|---|---|
| Barriers | Count of barriers on the route, per [barrier_definition.json](barrier_definition.json) (stairs, steep slope, narrow, rough surface, obstacle, uncovered in rain), once per edge per type. Unknown attributes are not barriers and are counted separately. |
| Extra distance | `(recommended length - baseline length) / baseline length`; baseline = Dijkstra on `distance_m` alone, ignoring all attributes. |
| Response time | Wall time of one `recommend()` call, median of 3 repeats. Target: every request < 2000 ms. |
| Explanation | Non-empty explanation text on every returned route. |
| Wheelchair stairs | Wheelchair routes containing a stairs edge (target: 0). |
| No route | Reported, with whether any route exists under the hard constraints. |

## Criteria (proposal 2.2)
1 data completeness, 2 wheelchair no stairs, 3 response time, 4 fewer barriers in >= 80% of queries,
5 extra distance <= 50%, 6 explanation on every route, 7 SUS >= 68. The summary shows criterion 4 two ways
because the proposal's wording is ambiguous: strictly fewer barriers needs the Dijkstra route to have a
barrier in the first place, so the report gives the share over all queries and over queries where the
baseline had barriers. Pick one reading in the final report and say why. Criterion 5 likewise lists
queries where the extra distance is forced by a hard constraint (baseline route has stairs for a wheelchair).

## Before the final run
1. Agree the numbers in `barrier_definition.json` with Member 1 (they must match `config/`) and cite the standard.
2. Write `evaluation/adapters/iars_adapter.py` (contract in `adapters/dev_stub.py`).
3. Run on `data/processed/`, not on synthetic data. Runs on `data/samples/` are labelled NOT EVIDENCE.
4. Keep `evaluation/results/dev_runs/` out of what you cite.

## Usability (SUS)
Questionnaire: `doc/evaluation/SUS_QUESTIONNAIRE.md`. Record anonymous ids (P01...) in a copy of
`sus/sus_responses_template.csv`, score with `scripts/score_sus.py`, publish only the aggregate.
With fewer than 5 participants the result is indicative only.
