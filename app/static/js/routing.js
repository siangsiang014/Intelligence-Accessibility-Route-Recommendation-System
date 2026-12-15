import {getDemoRoute} from './api.js';
import {clearRoute,showRoute,selectEndpoints} from './map.js';
const icon = '<svg class="icon" aria-hidden="true"><use href="#i-check"/></svg>';
export function initRouting(){
  const form=document.getElementById('route-form'),button=document.getElementById('find-route');
  const result=document.getElementById('route-result'),empty=document.getElementById('planner-empty'),error=document.getElementById('route-error');
  let generation=0;
  function invalidate(){generation++;result.removeAttribute('aria-busy');document.getElementById('sheet-label').textContent='Route planner';result.hidden=true;empty.hidden=false;error.hidden=true;button.disabled=false;button.querySelector('span').textContent='Find a route';clearRoute();selectEndpoints(form.start.value,form.destination.value);}
  form.addEventListener('change',invalidate);
  document.getElementById('swap').addEventListener('click',()=>{[form.start.value,form.destination.value]=[form.destination.value,form.start.value];invalidate();});
  form.addEventListener('submit',async event=>{
    event.preventDefault();invalidate();
    if(form.start.value===form.destination.value){error.textContent='Choose a destination different from your starting point.';error.hidden=false;document.getElementById('destination').focus();return;}
    const request=++generation;button.disabled=true;button.querySelector('span').textContent='Finding demo route…';result.hidden=false;empty.hidden=true;
    result.setAttribute('aria-busy','true');result.innerHTML='<div class="loading-lines">Preparing your example route…</div>';
    try{
      const route=await getDemoRoute({start:form.start.value,destination:form.destination.value,profile:form.profile.value,raining:form.rain.checked});
      if(request!==generation)return;
      result.innerHTML=`<div class="result-heading"><h2 id="result-title">Your example route</h2><span class="sample-label">Demo result</span></div><div class="route-distance">${route.distance} m<span>illustrative distance</span></div><div class="route-facts"><span>${icon}${route.stepFree?'Step-free example':'Steps allowed'}</span>${route.covered?`<span>${icon}Shelter considered</span>`:''}</div><p class="route-reason"></p><p class="route-warning"></p><button class="text-button result-action" type="button" id="clear-route">Clear route</button>`;
      result.querySelector('.route-reason').textContent=route.reason;result.querySelector('.route-warning').textContent=route.warning;
      document.getElementById('clear-route').addEventListener('click',invalidate);showRoute(route);
      document.getElementById('sheet-label').textContent='Your example route';
    }catch(problem){if(request!==generation)return;result.hidden=true;empty.hidden=false;error.textContent=problem.message||'The route could not load. Try again.';error.hidden=false;}
    finally{if(request===generation){result.removeAttribute('aria-busy');button.disabled=false;button.querySelector('span').textContent='Find a route';}}
  });
  selectEndpoints(form.start.value,form.destination.value);
}
