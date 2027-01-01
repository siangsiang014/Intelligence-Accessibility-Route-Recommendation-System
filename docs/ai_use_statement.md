# AI use statement

AI assistance was used to prepare the initial directory scaffold and draft
project documentation. Record subsequent AI assistance, human verification and
corrections before submission, following the course disclosure requirements.
Do not claim that scaffold placeholders are implemented or evaluated features.

## Issue #4 — cognitive engine (app/cognitive)

- **Tool**: Claude Code (Anthropic), used as a coding assistant across
  multiple working sessions on the `feature/cognitive-engine` branch.
- **Purpose**: implementing the cognitive engine in `app/cognitive/`
  (GitHub Issue #4) so `POST /api/route` uses it instead of the backend
  fallback router.
- **Material generated**: the modules `mobility_profiles.py`,
  `rule_engine.py`, `membership_functions.py`, `fuzzy_rules.py`,
  `fuzzy_engine.py`, `dijkstra.py`, `astar.py`, `explanation.py`,
  `route_engine.py`, `knowledge_base.py` and `frames.py`; the tests
  `test_rule_engine.py`, `test_fuzzy_engine.py`, `test_astar.py` and
  `test_routing.py`; and the documentation `docs/rule_base.md` and
  `docs/fuzzy_design.md`.
- **How it was used**: the work was done incrementally over several
  sessions (hard rules first, then search, then the fuzzy engine, then
  wiring and integration tests, then alignment with the Design report
  Tables 3.2–3.4 and rule R8). The Design report is the specification:
  the report's hard-rule table, Table 3.3 parameters and Table 3.4 rule
  base were transcribed into code, and deviations found during
  implementation (e.g. membership-function coverage gaps discovered by
  the rule-totality grid sweep) were corrected in the code, not the
  report.
- **Verification**: full pytest suite (88 tests passing, including the
  23 pre-existing backend tests) plus manual review of the modules,
  tests and documentation by **Muhammad Aniq bin Ahmad Iskander**.
- **Responsible member**: Muhammad Aniq bin Ahmad Iskander.

## Issues #9 and #10 — cognitive engine fixes (app/cognitive)

- **Tool**: Claude Code (Anthropic), used as a coding assistant on the
  `fix/cognitive-issues-9-10` branch.
- **Purpose**: fixing the bugs listed in Issue #9 and the first item of
  Issue #10 (using building frames for lift hours).
- **How it was used**: the bugs were listed by Member 2 in Issue #9. Claude
  (chat) checked them against the code and drafted the prompt, which Member 1
  ran in Claude Code. Claude Code wrote a failing test for each bug, then the
  code change, and updated the related documentation.
- **Material generated**: changes to `rule_engine.py`, `fuzzy_engine.py`,
  `route_engine.py`, `explanation.py`, `frames.py` and
  `knowledge_base.py`; tests in `test_rule_engine.py`,
  `test_fuzzy_engine.py`, `test_routing.py` and `test_knowledge_base.py`;
  updates to `docs/rule_base.md` and `docs/fuzzy_design.md`.
- **Verification**: full pytest suite (194 tests passing, 156 before the
  change) and `scripts/run_failure_cases.py` on the synthetic graph (E1 now
  passes; E5 is a manual browser check). Manual review by Member 1:
  Muhammad Aniq bin Ahmad Iskander read the changes in rule_engine.py, fuzzy_engine.py, frames.py and route_engine.py, ran the test suite (194 passed) and checked a wheelchair route in the app on 1 January 2027.
- **Responsible member**: Muhammad Aniq bin Ahmad Iskander.

## Claude chat (Member 1)

- **Tool**: Claude (Anthropic), chat app.
- **Purpose**: planning, explanations, drafting and code review.
- **Material generated**: `data/sample/sample_graph.json`, built from Member 1's
  description of the site; the prompts used with Claude Code; drafts of proposal
  Section 3.0 and Design report Section 1.0; the text for rule R8 in the Design
  report; checks of the survey file.
- **Not generated**: no campus measurements. Estimated values in the sample
  graph are labelled as estimates.
- **Verification**: Claude compared the Design report with the code and checked the references on 1 January 2027. Member 1's own check: **to be completed before submission**.
- **Responsible member**: Muhammad Aniq bin Ahmad Iskander.

## Data pipeline and evaluation (Member 4)

- **Tool**: Claude Code (Anthropic), used as a coding assistant on the `feature/data-evaluation` branch.
- **Purpose**: preparing the data contract, survey processing and evaluation tools in `data/`, `scripts/` and
  `evaluation/`.
- **Material generated**: `data/schemas/`, the synthetic graph in `data/sample/synthetic/`, the Member 4 scripts
  listed in `scripts/USAGE.md` (except `init_database.py`), `evaluation/` (protocol, barrier definition, adapters,
  weighted baseline, synthetic queries), `docs/evaluation/` (SUS questionnaire, session script, information sheet,
  consent form),
  `tests/unit/test_data_pipeline.py` and `tests/test_evaluation_engine.py`.
- **Not generated**: no campus measurement, SUS answer or evaluation result was produced by AI. The synthetic graph
  is invented test data and is labelled as such.
- **Verification**: automated tests, including a cross-check of the evaluation hard rules against
  `app/cognitive/rule_engine.py`. Manual review by Member 4: **to be completed and recorded here before submission**.
- **Responsible member**: Member 4.
