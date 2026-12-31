import {getRoute} from './api.js';
import {clearRoute,showRoute,selectEndpoints} from './map.js';
import {clearActiveIndoorRoute,renderRouteIndoorSteps,setActiveIndoorRoute} from './indoor.js';

const profileGuidance = {
  wheelchair: 'Excludes stairs, uncut kerbs and paths known to be too narrow for a wheelchair.',
  crutch: 'Considers steps, slope and surface conditions when comparing routes.',
  stroller: 'Avoids stairs and uncut kerbs, even when the detour is longer.',
  pedestrian: 'Routes may include stairs. Distance and walking difficulty both matter.',
};

export function initRouting(){
  const form=document.getElementById('route-form'),button=document.getElementById('find-route');
  const result=document.getElementById('route-result'),empty=document.getElementById('planner-empty'),error=document.getElementById('route-error');
  const planner=document.querySelector('.planner'),toggle=document.getElementById('sheet-toggle'),destination=document.getElementById('destination');
  let generation=0;
  const reducedMotion=()=>matchMedia('(prefers-reduced-motion: reduce)').matches;
  const scrollBehaviour=()=>reducedMotion()?'auto':'smooth';
  function updateGuidance(){
    const note=document.getElementById('profile-guidance');
    if(note)note.textContent=profileGuidance[form.profile.value]||profileGuidance.wheelchair;
  }
  // Immediate endpoint validation (F6): flag equal endpoints as soon as they
  // are chosen, not only on submit, and keep Find a route disabled meanwhile.
  // Submit-time validation below stays as a defensive check.
  function validateEndpoints(){
    const equal=form.start.value===form.destination.value;
    destination.setAttribute('aria-invalid',String(equal));
    if(equal){
      error.textContent='Choose a destination different from your starting point.';
      error.hidden=false;button.disabled=true;
    }else{
      error.textContent='';error.hidden=true;button.disabled=false;
    }
    return !equal;
  }
  function expandPlanner(){
    if(planner.classList.contains('is-collapsed')){
      planner.classList.remove('is-collapsed');
      toggle.setAttribute('aria-expanded','true');
    }
  }
  function revealResult(){
    // F1: bring the result heading, its warnings and the result actions
    // into view together (expanded sheet on mobile), then move focus to the
    // heading so keyboard and screen-reader users land on the result too.
    expandPlanner();planner.classList.add('has-result');
    requestAnimationFrame(()=>{
      document.getElementById('result-title')?.focus({preventScroll:true});
      result.scrollIntoView({behavior:scrollBehaviour(),block:'start'});
    });
  }
  function editRoute(){
    // Keep the result under the returning editor's reach, but hand editing
    // back to the form: un-expand the sheet, scroll up and focus Start.
    planner.classList.remove('has-result');expandPlanner();
    document.getElementById('start').focus();
  }
  function clearRouteAndRefocus(){
    // R1: clearing hides the result containing the focused Clear button,
    // which would drop keyboard focus to <body>. Invalidate as before
    // (preserving async generation guard and endpoint validation), then
    // return focus to Start -- always enabled, unlike Find a route when
    // endpoints match -- revealing the editing area.
    invalidate();expandPlanner();
    document.getElementById('start').focus();
  }
  function invalidate(){
    generation++;result.removeAttribute('aria-busy');
    planner.classList.remove('has-result');
    document.getElementById('sheet-label').textContent='Route planner';
    result.hidden=true;empty.hidden=false;
    button.querySelector('span').textContent='Find a route';
    updateGuidance();validateEndpoints();
    clearRoute();clearActiveIndoorRoute();selectEndpoints(form.start.value,form.destination.value);
  }
  form.addEventListener('change',invalidate);
  document.getElementById('swap').addEventListener('click',()=>{[form.start.value,form.destination.value]=[form.destination.value,form.start.value];invalidate();});
  form.addEventListener('submit',async event=>{
    event.preventDefault();invalidate();
    if(!validateEndpoints()){destination.focus();return;}
    const request=++generation;button.disabled=true;button.querySelector('span').textContent='Finding route…';result.hidden=false;empty.hidden=true;
    result.setAttribute('aria-busy','true');result.innerHTML='<div class="loading-lines">Checking paths…</div>';
    try{
      const route=await getRoute({start:form.start.value,destination:form.destination.value,profile:form.profile.value,raining:form.rain.checked});
      if(request!==generation)return;

      const title = route.reachable ? 'Recommended route' : 'No feasible route';
      result.innerHTML = `
        <div class="result-heading"><h2 id="result-title" tabindex="-1"></h2></div>
        <p class="route-warning">Prototype data. Check conditions before travelling.</p>
        <div class="result-actions">
          <button class="text-button result-action" type="button" id="edit-route">Edit route</button>
          <button class="text-button result-action" type="button" id="clear-route">Clear route</button>
        </div>
        <div class="route-distance" hidden></div>
        <div class="route-facts" hidden></div>
        <p class="route-reason"></p>`;
      result.querySelector('h2').textContent = title;
      document.getElementById('sheet-label').textContent = title;
      result.querySelector('.route-reason').textContent = route.explanation ||
        (route.blocking_reasons || []).join(', ').replaceAll('_', ' ');
      if (route.reachable) {
        const distance = result.querySelector('.route-distance');
        distance.hidden = false;
        distance.textContent = route.distance_m + ' m';
        const facts = result.querySelector('.route-facts');
        facts.hidden = false;
        const labels = [route.step_free ? 'Step-free' : 'May include steps'];
        if (Number.isFinite(route.covered_ratio)) labels.push(Math.round(route.covered_ratio * 100) + '% covered');
        for (const label of labels) {
          const fact = document.createElement('span');
          fact.textContent = label;
          facts.append(fact);
        }
        showRoute(route.leaflet_points);
        setActiveIndoorRoute(route);
        renderRouteIndoorSteps(route, result);
      } else {
        clearRoute();
        clearActiveIndoorRoute();
        result.querySelector('.route-warning').textContent = 'No path meets the current constraints. Check another entrance or try again later.';
      }
      for (const warning of route.warnings || []) {
        const note = document.createElement('p');
        note.className = 'route-warning';
        note.textContent = warning;
        result.append(note);
      }
      document.getElementById('clear-route').addEventListener('click',clearRouteAndRefocus);
      document.getElementById('edit-route').addEventListener('click',editRoute);
      revealResult();
    }catch(problem){if(request!==generation)return;result.hidden=true;empty.hidden=false;error.textContent=problem.message||'The route could not load. Try again.';error.hidden=false;}
    finally{if(request===generation){result.removeAttribute('aria-busy');button.disabled=false;button.querySelector('span').textContent='Find a route';}}
  });
  updateGuidance();
  selectEndpoints(form.start.value,form.destination.value);
}
