# Intelligent Accessibility Route Recommendation System

SCSE3103 Cognitive Computing project for accessible campus route recommendations.
The application follows the proposed Flask `app/` structure.

## Project structure

```text
.
|-- .github/
|   |-- workflows/tests.yml
|   |-- ISSUE_TEMPLATE/
|   |   |-- bug_report.md
|   |   `-- feature_request.md
|   `-- pull_request_template.md
|-- app/
|   |-- __init__.py
|   |-- config.py
|   |-- api/                    # Flask endpoints and admin authentication
|   |-- cognitive/              # Graph, frames, profiles, rules, fuzzy logic and routing
|   |-- database/               # SQLite connection.py, schema.sql and repository.py
|   |-- services/               # Location/report services and validation
|   |-- templates/              # base, index, report, admin_login and admin HTML
|   `-- static/
|       |-- css/                # style.css and responsive.css
|       |-- js/                 # app, api, map, routing, geolocation, reports and pwa
|       |-- icons/              # PWA icons to be designed during frontend work
|       |-- manifest.json
|       `-- service-worker.js
|-- data/
|   |-- raw/
|   |-- processed/
|   |-- sample/
|   |-- README.md
|   `-- LICENSE.md
|-- scripts/                    # Import, preprocess, validate and initialize database
|-- tests/                      # pytest test modules and conftest.py
|-- evaluation/
|   |-- test_cases.csv
|   |-- weighted_baseline.py
|   |-- benchmark.py
|   |-- metrics.py
|   |-- results/
|   `-- usability/
|-- docs/                       # Architecture, requirements, API and project documentation
|-- instance/                   # Ignored local SQLite/runtime data; .gitkeep retained
|-- .env.example
|-- .gitignore
|-- requirements.txt
|-- README.md
|-- run.py
`-- SCSE3103 COGNITIVE COMPUTING PROPOSAL.pdf
```

## Status

Structure only. Python modules, templates, stylesheets and scripts are labelled
placeholders. No Flask factory, API, database tables, algorithms, UI or tests
are implemented. `run.py` does not start a server yet. CI checks Python syntax
only until executable tests are introduced.

Data files contain empty collections or placeholder comments; they are not
survey results. The manifest is an empty placeholder and the service worker
has no functionality. Actual `icon-192.png` and `icon-512.png` assets will be
added during frontend work; the icons folder currently contains `.gitkeep`.
Dependencies are proposed and unpinned pending shared environment validation.

## Stack and ownership

| Member | Responsibility | Main paths |
| --- | --- | --- |
| 1 | Cognitive computing | `app/cognitive/` |
| 2 | Flask backend and SQLite | `app/api/`, `app/database/`, `app/services/` |
| 3 (Danial) | Frontend, map, foreground location and PWA | `app/templates/`, `app/static/` |
| 4 | Data and evaluation | `data/`, `scripts/`, `evaluation/` |

Stack: Python, Flask, NetworkX, scikit-fuzzy, SQLite, GeoJSON, HTML, CSS,
JavaScript, Leaflet, PWA and browser Geolocation API. All members contribute
documentation and testing. Coordinate shared application setup with Member 2.

## Scope and integration

The selected zone includes N28A, N28, N24, Nasi Kandar Osman and UTM Digital.
The system supports four mobility profiles, manual rain selection and recorded
lift hours. It will combine hard constraints, fuzzy walkway difficulty and A*
with explanations and uncertainty warnings. Reports require administrator
verification before map changes.

The revised scope includes PWA installation and optional foreground location
updates, with manual selection and tracking start/stop controls. Background
tracking, automatic rerouting, turn-by-turn directions and indoor navigation
remain excluded. PWA installation does not imply offline maps or routing.
The supplied PDF predates these scope additions.

Frontend can start with labelled mock responses while backend and algorithms
are developed. Agree on [API contracts](docs/api_specification.md) first.
See [architecture and responsibilities](docs/architecture.md),
[requirements and evaluation targets](docs/requirements.md),
[data guidance](data/README.md) and [user guide status](docs/user_guide.md).
