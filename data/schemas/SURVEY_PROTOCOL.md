# Field survey protocol

Use this when recording walkways and buildings in the study zone (N28A, N28, N24, Osman Restaurant,
UTM Digital). Fill `nodes.csv`, `edges.csv`, `buildings.csv` (headers in `templates/`), one row per
junction / walkway segment / building. Field meanings are in [DATA_DICTIONARY.md](DATA_DICTIONARY.md).

## Before going out
1. Run `scripts/fetch_osm.py` and `scripts/osm_to_candidates.py` to get a pre-filled candidate list.
2. Print the candidate map. Mark paths that are missing from OSM or do not connect.
3. Agree one surveyor code per person (S1, S2, ...). Names never go in the data files.

## Per walkway segment (edge)
A segment runs between two nodes (junction, entrance or building) and should have one consistent
character. Split it where the surface, slope or width changes clearly.

| Field | How to record |
|---|---|
| `stairs`, `stair_count` | `yes` if any step on the segment; count steps. `no` only if you walked it. |
| `ramp` | `yes` if a ramp is the way past a level change on this segment. |
| `slope_deg` | Phone inclinometer app on the steepest sustained stretch, absolute degrees. Take the reading twice. A 1 m spirit level plus a ruler (rise/run) also works: degrees = atan(rise/run). |
| `width_m` | Tape measure at the **narrowest** clear point (bins, poles, parked motorcycles reduce it). |
| `surface` | smooth_paved, rough_paved, tiles, gravel, grass, dirt. |
| `covered` | `yes` fully roofed, `partial`, `no`. Judge it as if it were raining sideways: gaps count. |
| `obstacles` | Describe fixed or recurring obstacles. Write `none` when you checked and it is clear. |
| `distance_m` | Wheel or measure the walked length, or take it from the map. It must never be shorter than the straight line between the two nodes. |
| `observed_date` | The day you were there (YYYY-MM-DD). |
| `verification_status` | `unverified` for a first pass, `verified` after a second person checks it, `disputed` if two surveyors disagree. |

If you did not measure something, **leave it blank**. Blank means unknown and the system will warn about
it. Never guess a number and never write `no` for something you did not check.

## Per building
Lift available (`yes`/`no`), lift operating hours (HH:MM open/close, days), where the ramps are, and
which entrance nodes belong to the building. Ask building management or read the posted notice and
write down where the information came from in `notes`.

## Privacy and ethics
- Do not photograph people. Photos of walkways are fine but are kept out of the repository unless anonymised.
- No names, phone numbers or student IDs in any CSV.
- OSM-derived rows keep `source=osm` and the ODbL attribution file stays with the dataset.

## After the survey
```
python scripts/validate_data.py data/raw/survey
python scripts/prepare_graph.py --input data/raw/survey
```
Fix every `ERROR`. Read the warnings: unknown values, stale dates and unverified rows are exactly what
the app must warn users about.
