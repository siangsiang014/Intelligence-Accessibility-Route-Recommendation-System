// Frontend demo adapter. Replace with agreed API calls when the backend is ready.
// These coordinates, routes and attributes are illustrative, not survey data.
export const locations = [
  { id: 'N28A', name: 'N28A', description: 'Faculty of Computing', position: [1.564711, 103.637523] },
  { id: 'N28', name: 'N28', description: 'Faculty of Computing', position: [1.564035, 103.638059] },
  { id: 'N24', name: 'N24', description: 'Campus building', position: [1.562968, 103.639172] },
  { id: 'OSMAN', name: 'Nasi Kandar Osman', description: 'Campus dining', position: [1.562668, 103.639947] },
  { id: 'UTM_DIGITAL', name: 'UTM Digital', description: 'Campus destination', position: [1.562515, 103.638907] },
];
export const profileNames = { wheelchair: 'wheelchair', crutch: 'crutch / elderly', stroller: 'stroller', pedestrian: 'walking' };
// Single source for the label shown in selects, map titles and popups, so a
// bare building code is never the only way a place is named. Descriptions are
// the existing illustrative ones above; nothing here is surveyed data.
export function locationLabel(place) { return `${place.name} · ${place.description}`; }
export async function getDemoRoute({start, destination, profile, raining}) {
  const from = locations.find(place => place.id === start);
  const to = locations.find(place => place.id === destination);
  if (!from || !to || !(profile in profileNames)) throw new Error('Choose valid locations and a mobility profile.');
  if (start === destination) throw new Error('Choose a destination different from your starting point.');
  await new Promise(resolve => setTimeout(resolve, 420));
  const a = from.position, b = to.position;
  const stepFree = profile !== 'pedestrian';
  // A synthetic bent line demonstrates state changes; this is NOT a pathfinder.
  const bend = raining ? .00065 : stepFree ? .0003 : .00006;
  const points = [a, [a[0] - .00018, a[1] + bend], [(a[0]+b[0])/2, (a[1]+b[1])/2 + bend], [b[0]+.00016, b[1]], b];
  let metres=0;
  for(let i=1;i<points.length;i++) metres+=Math.hypot((points[i][0]-points[i-1][0])*111320,(points[i][1]-points[i-1][1])*111280);
  const distance = Math.round(metres / 5) * 5;
  const reason = raining
    ? `In this example, the ${profileNames[profile]} profile takes a longer path to illustrate a preference for shelter in rain.${stepFree ? ' The sample also avoids steps.' : ''}`
    : stepFree ? `In this example, the ${profileNames[profile]} profile uses a step-free detour instead of the shorter path with stairs.`
    : 'In this example, the walking profile takes the shorter path. Stairs are allowed for this profile.';
  return { points, distance, stepFree, covered: raining, reason,
    warning: 'Illustrative geometry and accessibility details only. This route has not been surveyed or checked by the routing engine. Do not use it for navigation.' };
}
