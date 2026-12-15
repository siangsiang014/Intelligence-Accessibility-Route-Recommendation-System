# Scripts: usage

Python 3.10+, standard library only (no `pip install`). Run from the repository root.
Shared code: `iars_data.py` (loading, validation, graph, Dijkstra), `iars_eval.py` (barriers, route metrics).

| Script | Input -> output |
|---|---|
| `fetch_osm.py --bbox S,W,N,E` | Overpass API -> `data/raw/osm/overpass_*.json` + `.meta.json` (needs internet) |
| `osm_to_candidates.py <osm.json> --out DIR` | OSM export -> candidate `nodes/edges/buildings.csv` (+ `ATTRIBUTION.md`) to complete by survey |
| `validate_data.py DIR [--report f.json]` | dataset dir -> console report; exit 1 on errors |
| `prepare_graph.py --input DIR [--output data/processed]` | validated dataset -> normalised CSVs, `campus_graph.geojson`, `buildings.json`, `data_quality_report.json` |
| `make_synthetic_sample.py` | -> `data/samples/synthetic/*.csv` |
| `generate_queries.py --data DIR --out file.json` | dataset -> 32 standard + edge-case queries |
| `run_benchmark.py --data DIR --queries f.json --adapter A.py --out DIR` | queries + recommender -> `per_query.csv`, `results.json`, `summary.md` |
| `score_sus.py responses.csv --out sus_summary.json` | SUS answers -> mean, SD, pass/fail (aggregated output only) |

## Typical flow
```
python scripts/fetch_osm.py --bbox S,W,N,E
python scripts/osm_to_candidates.py data/raw/osm/overpass_XXXX.json --out data/raw/osm/candidates
# field survey -> data/raw/survey/{nodes,edges,buildings}.csv  (see data/schemas/SURVEY_PROTOCOL.md)
python scripts/validate_data.py data/raw/survey
python scripts/prepare_graph.py --input data/raw/survey
python scripts/generate_queries.py --data data/processed --out evaluation/queries/queries.json
python scripts/run_benchmark.py --data data/processed --queries evaluation/queries/queries.json \
       --adapter evaluation/adapters/iars_adapter.py --out evaluation/results/run_01
```

## Tests
```
python -m unittest discover -s tests/unit -p "test_data_pipeline.py" -v
```
