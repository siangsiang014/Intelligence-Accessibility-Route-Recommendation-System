# Contribution log

Record each member's actual work, dates and links to issues or pull requests.

| Member | Date | Work | Links |
|--------|------|------|-------|
| Muhammad Aniq bin Ahmad Iskander | 2026-12-22 | Implemented the cognitive engine (Issue #4) on `feature/cognitive-engine`: hard rules R1–R8 and missing-data policy (`rule_engine.py`, `mobility_profiles.py`), Mamdani difficulty engine with Table 3.3/3.4 parameters and rules F1–F12 (`membership_functions.py`, `fuzzy_rules.py`, `fuzzy_engine.py`), Dijkstra baseline and admissible A* (`dijkstra.py`, `astar.py`), explanation/warning templates (`explanation.py`), pipeline wiring with lift backup routes and pending-report priority (`route_engine.py`), unit and integration tests (rule engine, fuzzy engine incl. rule-totality grid sweep, A*, POST /api/route sample-graph scenarios, lift backup), and documentation (`docs/rule_base.md`, `docs/fuzzy_design.md`). Reviewed and verified: 88 tests passing. | Issue #4, branch `feature/cognitive-engine` |
| Raid (Member 4) | 2027-01-01 | Data and evaluation tools on `feature/data-evaluation`: Unified CSV Contract v1.0 with validation, survey merge, processed outputs, synthetic test graph, barrier definition aligned with the engine, engine adapter, weighted baseline, three-way benchmark, SUS questionnaire and scoring, tests. Prepared with AI assistance (see `docs/ai_use_statement.md`). Field survey data and SUS results are not collected yet. | Issue #6, branch `feature/data-evaluation` |
