# Evaluation

`queries/` will hold at least 30 route queries spanning all four mobility
profiles and dry/rain conditions. `results/` will hold generated comparison
metrics and evidence. Evaluation tools belong in `scripts/` and reusable
algorithm code belongs in `src/iars/`.

Compare accessibility-aware A* against distance-only Dijkstra. Record barriers,
extra distance and request response time, plus explanation availability and
wheelchair stair avoidance. Define what counts as a barrier before running the
comparison. Report unreachable routes, zero-distance queries and cases where
safety constraints require exceeding the distance target explicitly.

Keep usability methodology and SUS materials in `doc/evaluation/`; publish only
anonymized or aggregated results. The proposal's targets are listed in the root
README. No benchmark queries or measured results exist yet.
