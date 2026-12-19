import {locations,loadLocations,locationLabel} from './api.js';
import {initMap} from './map.js';
import {initRouting} from './routing.js';
import {initGeolocation} from './geolocation.js';

const TRIP_KEY='utm-access-trip-setup-v1';
const startSelect=document.getElementById('start'),destinationSelect=document.getElementById('destination');

async function bootstrap(){
  try{
    await loadLocations();
  }catch(err){
    const errorEl=document.getElementById('route-error');
    if(errorEl){errorEl.textContent=err.message;errorEl.hidden=false;}
    return;
  }
  for(const id of ['start','destination']){
    const select=document.getElementById(id);
    for(const place of locations){const option=document.createElement('option');option.value=place.id;option.textContent=locationLabel(place);select.append(option);}
  }
  if(locations.length>=2){
    const n28=locations.find(p=>p.id==='N28_ENT');
    const n28a=locations.find(p=>p.id==='N28A_ENT');
    startSelect.value=n28?n28.id:locations[0].id;
    destinationSelect.value=n28a?n28a.id:locations[1].id;
  }
  restoreTrip();
  initMap();initRouting();initGeolocation();
}
function restoreTrip(){
  let saved;
  try{saved=JSON.parse(sessionStorage.getItem(TRIP_KEY)||'null');}catch{return;}
  if(!saved)return;
  const ids=new Set(locations.map(place=>place.id));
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
const form=document.getElementById('route-form');
form.addEventListener('change',saveTrip);
document.getElementById('swap').addEventListener('click',saveTrip);
const toggle=document.getElementById('sheet-toggle');
toggle.addEventListener('click',()=>{
  const collapsed=document.querySelector('.planner').classList.toggle('is-collapsed');
  toggle.setAttribute('aria-expanded',String(!collapsed));
});
bootstrap();
