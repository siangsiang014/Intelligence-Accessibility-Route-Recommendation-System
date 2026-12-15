import {locations} from './api.js';
import {initMap} from './map.js';
import {initRouting} from './routing.js';
import {initGeolocation} from './geolocation.js';
for(const id of ['start','destination']){
  const select=document.getElementById(id);
  for(const place of locations){const option=document.createElement('option');option.value=place.id;option.textContent=place.name;select.append(option);}
}
document.getElementById('start').value='N28A';
document.getElementById('destination').value='UTM_DIGITAL';
initMap();initRouting();initGeolocation();
const toggle=document.getElementById('sheet-toggle');
toggle.addEventListener('click',()=>{
  const collapsed=document.querySelector('.planner').classList.toggle('is-collapsed');
  toggle.setAttribute('aria-expanded',String(!collapsed));
});
