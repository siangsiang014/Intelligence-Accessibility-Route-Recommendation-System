# Scripts: usage

Python 3.10+, run from the repository root. The data scripts use the standard library only. The benchmark
with the project engine and `init_database.py` also need `requirements.txt`.

Shared code: `iars_data.py` (loading, validation, graph, Dijkstra), `iars_eval.py` (barriers, hard rules, route
metrics), `iars_app.py` (loads a CSV dataset into in-memory SQLite for the engine).

| Script | Input -> output |
|---|---|
| `fetch_osm.py --bbox S,W,N,E` | Overpass API -> `data/raw/osm/overpass_*.json` + `.meta.json` (needs internet) |
| `osm_to_candidates.py <osm.json> --out DIR` | OSM export -> candidate `nodes/edges/buildings.csv` (+ `ATTRIBUTION.md`) to complete by survey |
| `merge_survey.py --outdoor DIR [--indoor DIR] --output DIR` | outdoor + indoor survey -> one dataset; writes nothing on ID collisions, orphan nodes or errors |
| `validate_data.py DIR [--report f.json]` | dataset dir -> console report; exit 1 on errors |
| `prepare_graph.py --input DIR [--output data/processed]` | validated dataset -> normalised CSVs, `nodes.geojson`, `edges.geojson`, `buildings.json`, `data_quality_report.json` |
| `init_database.py --csv-dir DIR --reset` | processed CSVs -> SQLite (Member 2) |
| `make_synthetic_sample.py` | -> `data/sample/synthetic/*.csv` |
| `generate_queries.py --data DIR --out file.json` | dataset -> 32 standard + edge-case queries |
| `run_benchmark.py --data DIR --queries f.json --out DIR` | project engine vs distance-only vs weighted baseline -> `per_query.csv`, `comparison.csv`, `results.json`, `summary.md` |
| `score_sus.py responses.csv --out sus_summary.json` | SUS answers -> mean, SD, pass/fail (aggregated output only) |

## From survey to results

```powershell
python scripts/merge_survey.py --outdoor data/raw/survey/outdoor --output data/raw/survey/merged
python scripts/validate_data.py data/raw/survey/merged --report data/processed/validation_report.json
python scripts/prepare_graph.py --input data/raw/survey/merged
python scripts/init_database.py --csv-dir data/processed --reset
python scripts/generate_queries.py --data data/processed --out evaluation/queries/queries_final.json
python scripts/score_sus.py evaluation/usability/sus_responses.csv --out evaluation/results/final/sus_summary.json
python scripts/run_benchmark.py --data data/processed --queries evaluation/queries/queries_final.json --sus evaluation/results/final/sus_summary.json --out evaluation/results/final
```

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
