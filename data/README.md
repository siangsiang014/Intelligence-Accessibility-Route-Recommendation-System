# Campus data

- `raw/`: original OpenStreetMap exports and field survey observations.
- `processed/`: validated graph and building facility frames used by the app.
- `samples/`: clearly labelled synthetic examples for development and demos.
- `schemas/`: agreed formats, units, required attributes and validation rules.

Plan walkway attributes for distance, stairs, ramps, slope, width, surface,
cover and obstacles. Building frames should include lift availability, ramp
locations and lift operating hours. Preserve source, observation time and
verification status so the app can identify old or unverified information.
Do not invent campus measurements or treat missing values as accessible.

Document source attribution and licensing with each imported dataset. Keep
personal report details and identifiable survey responses out of versioned data.
