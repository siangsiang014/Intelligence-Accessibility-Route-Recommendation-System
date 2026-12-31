import {locations,loadLocations,locationLabel} from './api.js';
import {initMap} from './map.js';
import {initRouting} from './routing.js';
import {initGeolocation} from './geolocation.js';
import {initIndoor} from './indoor.js';

// Trip setup remembered only for this browser tab/session, so going to
// "Report a barrier" and back does not reset the planner. Only the
// non-sensitive selections below are kept: never GPS coordinates, location
// history, or a route result (a restored trip starts with no result, so a
// stale route can never disagree with the restored inputs).
const TRIP_KEY='utm-access-trip-setup-v1';
const startSelect=document.getElementById('start'),destinationSelect=document.getElementById('destination');
function restoreTrip(){
  let saved;
  try{saved=JSON.parse(sessionStorage.getItem(TRIP_KEY)||'null');}catch{return;}
  if(!saved)return;
  const ids=new Set(locations.map(place=>place.id));
  // Ignore a saved pair with equal endpoints; keep the defaults instead.
  if(ids.has(saved.start)&&ids.has(saved.destination)&&saved.start!==saved.destination){
    startSelect.value=saved.start;destinationSelect.value=saved.destination;
  }
  const profile=document.querySelector(`input[name="profile"][value="${CSS.escape(String(saved.profile??''))}"]`);
  if(profile)profile.checked=true;
  document.getElementById('rain').checked=Boolean(saved.raining);
}
function saveTrip(){
  try{
    sessionStorage.setItem(TRIP_KEY,JSON.stringify({
      start:startSelect.value,destination:destinationSelect.value,
      profile:document.querySelector('input[name="profile"]:checked')?.value,
      raining:document.getElementById('rain').checked,
    }));
  }catch{/* Storage can be unavailable (private mode); the planner still works. */}
}
const toggle=document.getElementById('sheet-toggle');
toggle.addEventListener('click',()=>{
  const collapsed=document.querySelector('.planner').classList.toggle('is-collapsed');
  toggle.setAttribute('aria-expanded',String(!collapsed));
});

async function bootstrap() {
  const form = document.getElementById('route-form');
  const button = document.getElementById('find-route');
  const swap = document.getElementById('swap');
  const error = document.getElementById('route-error');
  const controls = [startSelect, destinationSelect, swap, button, document.getElementById("use-location"), ...document.querySelectorAll('.map-controls button')];
  controls.forEach(control => control.disabled = true);
  button.querySelector('span').textContent = 'Loading locations…';
  try {
    await loadLocations();
    if (locations.length < 2) throw new Error('At least two locations are needed to plan a route.');
    const hasIndoorPlaces = locations.some(place => place.is_indoor);
    if (!hasIndoorPlaces) {
      for (const place of locations) {
        for (const select of [startSelect, destinationSelect]) {
          select.add(new Option(locationLabel(place), place.id));
        }
      }
    } else {
      for (const select of [startSelect, destinationSelect]) {
        const outdoorGroup = document.createElement('optgroup');
        outdoorGroup.label = 'Campus · Outdoor & Entrances';
        const indoorGroups = new Map();
        for (const place of locations) {
          const opt = new Option(locationLabel(place), place.id);
          if (place.is_indoor && place.building_id) {
            const key = String(place.building_id).toUpperCase();
            if (!indoorGroups.has(key)) {
              const g = document.createElement('optgroup');
              g.label = `Block ${key} · Indoor`;
              indoorGroups.set(key, g);
            }
            indoorGroups.get(key).append(opt);
          } else {
            outdoorGroup.append(opt);
          }
        }
        select.append(outdoorGroup, ...indoorGroups.values());
      }
    }
    startSelect.value = (locations.find(p => p.id === 'N28_ENT') || locations[0]).id;
    destinationSelect.value = (locations.find(p => p.id === 'N28A_ENT' && p.id !== startSelect.value)
      || locations.find(p => p.id !== startSelect.value)).id;
    restoreTrip();
    controls.forEach(control => control.disabled = false);
    initMap();
    initRouting();
    initGeolocation();
    initIndoor({
      onSelectEndpoint(field, nodeId) {
        const target = field === 'start' ? startSelect : destinationSelect;
        if ([...target.options].some(o => o.value === nodeId)) {
          target.value = nodeId;
          form.dispatchEvent(new Event('change'));
        }
      },
    });
    form.addEventListener('change', saveTrip);
    swap.addEventListener('click', saveTrip);
    button.querySelector('span').textContent = 'Find a route';
  } catch (problem) {
    error.textContent = problem.message;
    error.hidden = false;
    button.type = 'button';
    button.disabled = false;
    button.querySelector('span').textContent = 'Reload planner';
    button.onclick = () => location.reload();
  }
}
bootstrap();
