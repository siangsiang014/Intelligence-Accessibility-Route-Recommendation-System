# Scripts: usage

Python 3.10+, run from the repository root. The data scripts use the standard library only. The benchmark
with the project engine and `init_database.py` also need `requirements.txt`.

Shared code: `iars_data.py` (loading, validation, graph, Dijkstra), `iars_eval.py` (barriers, hard rules, route
metrics), `iars_design.py` (design report metrics), `iars_app.py` (loads a CSV dataset into in-memory SQLite for the engine).

| Script | Input -> output |
|---|---|
| `fetch_osm.py --bbox S,W,N,E` | Overpass API -> `data/raw/osm/overpass_*.json` + `.meta.json` (needs internet) |
| `osm_to_candidates.py <osm.json> --out DIR` | OSM export -> candidate `nodes/edges/buildings.csv` (+ `ATTRIBUTION.md`) to complete by survey |
| `merge_survey.py --outdoor DIR [--indoor DIR] --output DIR` | outdoor + indoor survey -> one dataset; writes nothing on ID collisions, orphan nodes or errors |
| `validate_data.py DIR [--report f.json]` | dataset dir -> console report; exit 1 on errors |
| `prepare_graph.py --input DIR [--output data/processed]` | validated dataset -> normalised CSVs, `nodes.geojson`, `edges.geojson`, `buildings.json`, `data_quality_report.json` |
| `init_database.py --csv-dir DIR --reset` | processed CSVs -> SQLite (Member 2) |
| `make_synthetic_sample.py` | -> `data/sample/synthetic/*.csv` |
| `generate_queries.py --data DIR --pairs P.json --out file.json` | 5 chosen test pairs -> 40 queries of the design report; without `--pairs`, 32 random queries |
| `run_failure_cases.py --data DIR --out DIR` | cases E1-E8 through the Flask API in temporary databases -> `failure_cases.json`, `.md` |
| `run_sensitivity.py --data DIR --pairs P.json --out DIR` | how often routes change when a, b, w move -> `sensitivity.csv`, `.md` |
| `run_benchmark.py --data DIR --queries f.json --out DIR` | project engine vs distance-only vs weighted baseline -> `summary.md`, `per_query.csv`, `per_profile.csv`, `comparison.csv`, `failure_analysis.csv`, `results.json` |
| `score_sus.py responses.csv --out sus_summary.json` | SUS answers and task results -> mean, SD, pass/fail, task completion (aggregated output only) |

## From survey to results

```powershell
python scripts/merge_survey.py --outdoor data/raw/survey/outdoor --output data/raw/survey/merged
python scripts/validate_data.py data/raw/survey/merged --report data/processed/validation_report.json
python scripts/prepare_graph.py --input data/raw/survey/merged
python scripts/init_database.py --csv-dir data/processed --reset
python scripts/run_sensitivity.py --data data/processed --pairs evaluation/queries/pairs_final.json --out evaluation/results/final
python scripts/generate_queries.py --data data/processed --pairs evaluation/queries/pairs_final.json --out evaluation/queries/queries_final.json
python scripts/run_failure_cases.py --data data/processed --out evaluation/results/final
python scripts/score_sus.py evaluation/usability/sus_responses.csv --out evaluation/results/final/sus_summary.json
python scripts/run_benchmark.py --data data/processed --queries evaluation/queries/queries_final.json --sus evaluation/results/final/sus_summary.json --cases evaluation/results/final/failure_cases.json --out evaluation/results/final
```

Copy `evaluation/queries/pairs_template.json` to `pairs_final.json` first and fill in 5 test pairs, some calibration
pairs and a time within lift hours. Leave out `--sus` until the usability sessions are done.

Add `--indoor data/raw/survey/indoor` to the first command only if indoor corridors are surveyed as a graph.
`init_database.py --reset` clears the local graph and reports before importing.

## Try it on the synthetic graph (not evidence)

```powershell
python scripts/run_benchmark.py --data data/sample/synthetic --queries evaluation/queries/queries_synthetic.json --out evaluation/results/dev_runs/engine
```

Without `requirements.txt`, add `--adapter evaluation/adapters/dev_stub.py --no-ablation`.

## Tests

```powershell
python -m unittest discover -s tests/unit -p "test_data_pipeline.py" -v
python -m pytest -q tests/test_evaluation_engine.py
```
