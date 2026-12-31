# Campus data

- `schemas/`: Unified CSV Contract v1.0 (`fields.json`), data dictionary, survey protocol and empty templates.
- `raw/`: original OSM exports and survey records. Put survey tables in `raw/survey/outdoor/` and, only if indoor
  corridors are surveyed, `raw/survey/indoor/`.
- `processed/`: output of `scripts/prepare_graph.py`. The files there are still **empty placeholders**: no surveyed
  outdoor graph has been imported yet.
- `sample/sample_graph.json`: illustrative graph used by the app until survey data is loaded.
- `sample/synthetic/`: invented CSV graph for tests and benchmark dry runs. Never evidence.

Preserve source, observation date and verification status. Keep unknown values (blank) distinct from verified
absence of a barrier. Fields and units: [schemas/DATA_DICTIONARY.md](schemas/DATA_DICTIONARY.md). Commands:
[scripts/USAGE.md](../scripts/USAGE.md). Do not commit personal report information or identifiable usability responses.
