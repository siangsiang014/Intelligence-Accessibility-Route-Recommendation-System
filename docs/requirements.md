# Requirements

## Planned scope

- Campus zone: N28A, N28, N24, Nasi Kandar Osman and UTM Digital.
- Profiles: wheelchair, crutch or elderly, stroller and regular pedestrian.
- Manual rain toggle and recorded lift operating hours.
- Profile-specific constraints, Mamdani fuzzy inference and A* routing.
- Route explanations, uncertain-data warnings and administrator-verified reports.
- Responsive web UI, PWA installation on supported devices and optional
  foreground location marker with accuracy, start/stop controls and manual fallback.
- No location history stored by default or continuous coordinate uploads.

Excluded: indoor navigation, background tracking, automatic rerouting,
turn-by-turn directions, vehicle/bus routes and live weather/crowd feeds.
PWA installation does not imply offline maps or offline route computation.

## Targets to evaluate

- Every walkway has stairs, ramp, slope, width and cover attributes.
- Wheelchair routes contain no stairs; each route includes an explanation.
- Route response below 2 seconds.
- Fewer barriers than distance-only Dijkstra in at least 80% of queries.
- Extra distance no more than 50% of the shortest route.
- At least 30 route queries covering all profiles and both weather states.
- SUS score at least 68.
- Verify foreground location updates and permission-denial fallback.
- Verify PWA installation on at least one supported mobile device.

Targets are not measured results. Record unreachable routes and cases where
hard constraints prevent meeting the distance target. Also compare a simple
accessibility-weighted baseline to evaluate the contribution of fuzzy logic.
