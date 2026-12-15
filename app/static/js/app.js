import {locations,locationLabel} from './api.js';
import {initMap} from './map.js';
import {initRouting} from './routing.js';
import {initGeolocation} from './geolocation.js';

// Trip setup remembered only for this browser tab/session, so going to
// "Report a barrier" and back does not reset the planner. Only the
// non-sensitive selections below are kept: never GPS coordinates, location
// history, or a route result (a restored trip starts with no result, so a
// stale route can never disagree with the restored inputs).
const TRIP_KEY='utm-access-trip-setup-v1';
const startSelect=document.getElementById('start'),destinationSelect=document.getElementById('destination');
for(const id of ['start','destination']){
  const select=document.getElementById(id);
  for(const place of locations){const option=document.createElement('option');option.value=place.id;option.textContent=locationLabel(place);select.append(option);}
}
startSelect.value='N28A';
destinationSelect.value='UTM_DIGITAL';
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
restoreTrip();
initMap();initRouting();initGeolocation();
const form=document.getElementById('route-form');
form.addEventListener('change',saveTrip);
// Registered after initRouting's swap handler, so it reads the swapped values.
document.getElementById('swap').addEventListener('click',saveTrip);
const toggle=document.getElementById('sheet-toggle');
toggle.addEventListener('click',()=>{
  const collapsed=document.querySelector('.planner').classList.toggle('is-collapsed');
  toggle.setAttribute('aria-expanded',String(!collapsed));
});
