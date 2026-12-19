// Backend API adapter connecting the frontend to Flask REST endpoints.
export let locations = [];

export const profileNames = {
  wheelchair: 'wheelchair',
  crutch: 'crutch / elderly',
  stroller: 'stroller',
  pedestrian: 'walking',
};

export function locationLabel(place) {
  return place.description ? `${place.name} · ${place.description}` : place.name;
}

export async function loadLocations() {
  const response = await fetch('/api/locations');
  if (!response.ok) {
    throw new Error('Could not load campus locations from the backend.');
  }
  const data = await response.json();
  const seen = new Set();
  // Prefer entrance/building nodes; keep node_id as value so every node in the DB is selectable
  const mapped = [];
  for (const loc of data.locations || []) {
    if (seen.has(loc.node_id)) continue;
    seen.add(loc.node_id);
    mapped.push({
      id: loc.node_id,
      buildingId: loc.building_id || loc.id,
      name: loc.name,
      description: loc.description || loc.node_type,
      position: loc.position,
      verificationStatus: loc.verification_status,
      facilities: loc.facilities,
    });
  }
  locations = mapped;
  return locations;
}

export async function getRoute({ start, destination, profile, raining, query_time }) {
  const payload = {
    start,
    destination,
    profile,
    weather: raining ? 'raining' : 'clear',
  };
  if (query_time) payload.query_time = query_time;

  const response = await fetch('/api/route', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.message || 'Route request failed.');
  }

  if (!data.reachable) {
    const reasons = (data.blocking_reasons || []).join(', ');
    return {
      reachable: false,
      points: [],
      distance: 0,
      stepFree: false,
      covered: false,
      coveredRatio: 0,
      engine: data.engine,
      reason: data.explanation || 'No feasible route found.',
      blockingReasons: data.blocking_reasons || [],
      warning: (data.warnings || []).join(' ') || (reasons ? `Blocked by: ${reasons}.` : ''),
      responseTimeMs: data.response_time_ms,
    };
  }

  return {
    reachable: true,
    points: data.leaflet_points || [],
    distance: data.distance_m,
    stepFree: Boolean(data.step_free),
    covered: (data.covered_ratio || 0) > 0,
    coveredRatio: data.covered_ratio || 0,
    engine: data.engine,
    baselineComparison: data.baseline_comparison || null,
    reason: data.explanation || '',
    warning: (data.warnings || []).join(' '),
    responseTimeMs: data.response_time_ms,
  };
}

export const getDemoRoute = getRoute;
