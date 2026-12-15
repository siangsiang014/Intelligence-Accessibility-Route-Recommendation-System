# Campus data

- `raw/`: original OSM exports and survey records.
- `processed/`: validated nodes, walkways and building facility frames.
- `sample/`: synthetic development graphs.

Current GeoJSON collections and JSON arrays are empty placeholders. CSV files
contain a placeholder comment, not records; replace them with agreed headers
before importing. No survey observations or actual campus geometry are present.
The sample graph is also empty and does not establish a final data schema.

Preserve source, observation date and verification status. Keep unknown values
distinct from verified absence of a barrier. Document fields and units in
[the data dictionary](../docs/data_dictionary.md). Do not commit personal report
information or identifiable usability responses.
