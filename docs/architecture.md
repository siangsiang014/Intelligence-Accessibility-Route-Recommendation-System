# Architecture

One Flask application, with `app/` as the Python package. HTML/Jinja pages live
in `app/templates/`; browser assets live in `app/static/`.

| Layer | Path | Owner |
| --- | --- | --- |
| Cognitive reasoning and explanations | `app/cognitive/` | Member 1 |
| API requests and admin authentication | `app/api/` | Member 2 |
| SQLite connection, schema and repository | `app/database/` | Member 2 |
| Supporting services and validation | `app/services/` | Member 2 |
| Interface, Leaflet map, foreground location and PWA | `app/templates/`, `app/static/` | Member 3 (Danial) |
| Survey, preprocessing and evaluation | `data/`, `scripts/`, `evaluation/` | Member 4 |

All members contribute tests and documentation. Coordinate changes to
`app/__init__.py` and `app/config.py`, which belong to backend setup.

Recommendation flow: load graph and frames, remove unusable edges with hard
rules, compute profile-specific fuzzy difficulty, search with A*, and explain
the route and uncertain data. Administrator verification precedes map updates.

This repository contains a scaffold only, with no implemented application yet.
