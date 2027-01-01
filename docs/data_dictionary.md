# Data dictionary

Define field names, required values, units and null semantics before data entry.
Walkways need distance, stairs, ramp, slope, width, surface, cover and obstacles.
Building frames need entrances, ramps, lifts and lift operating hours. Preserve
source, observation date and verification status. Unknown does not mean safe.

The full field list is the Unified CSV Contract v1.0 in
[data/schemas/DATA_DICTIONARY.md](../data/schemas/DATA_DICTIONARY.md), enforced by
`scripts/validate_data.py`.

GeoJSON positions use longitude/latitude; Leaflet arrays normally use
latitude/longitude. Validate conversions explicitly. Data files currently
contain empty placeholders and do not describe surveyed campus conditions.
