# Tests

- `unit/`: graph validation, hard constraints, fuzzy scoring and routing.
- `integration/`: end-to-end recommendation, explanations, uncertainty warnings
  and report verification before map updates.
- `fixtures/`: small deterministic synthetic graphs and building records.

When implementation begins, cover stairs excluded for wheelchair users, lift
hours, rain and cover, unknown data, disconnected routes, identical endpoints
and nonnegative costs. Check A* against Dijkstra using the same weighted graph
for algorithm correctness; keep the distance-only Dijkstra comparison separate
for project evaluation.

Benchmark queries and measured results belong in `evaluation/`. No executable
tests or test dependencies have been added at the scaffold stage.
