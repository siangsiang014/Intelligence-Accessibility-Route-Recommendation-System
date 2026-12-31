export let locations = [];

export function locationLabel(place) {
  if (place.is_indoor && place.building_id && place.level > 0) {
    return `${place.name} · ${place.building_id} (Aras ${place.level})`;
  }
  return place.description && place.description !== place.name
    ? `${place.name} · ${place.description}` : place.name;
}

export async function request(path, method = 'GET', payload) {
  let response;
  try {
    response = await fetch('/api/' + path, {
      method,
      cache: 'no-store',
      headers: payload ? {'Content-Type': 'application/json'} : {},
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw new Error('Could not reach the server. Check your connection and try again.');
  }
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const detail = Object.values(data?.details || {}).join(' ');
    const error = new Error(detail || data?.message || 'Unexpected server response. Try again.');
    error.status = response.status;
    throw error;
  }
  return data;
}

export async function loadLocations() {
  const data = await request('locations');
  // Several entrances can share a building ID. Keep each node selectable.
  locations = data.locations.map(place => ({...place, id: place.node_id}));
  if (!locations.length) throw new Error('No campus locations are available. Ask the team to load the campus graph.');
  return locations;
}

export async function getRoute({start, destination, profile, raining}) {
  const route = await request('route', 'POST', {start, destination, profile, rain: raining});
  if (typeof route.reachable !== 'boolean' ||
      (route.reachable && (!route.leaflet_points?.length || !Number.isFinite(route.distance_m)))) {
    throw new Error('Incomplete route received. Please try again.');
  }
  return route;
}
