import {getDemoRoute} from './api.js';
import {clearRoute,showRoute,selectEndpoints} from './map.js';
const icon = '<svg class="icon" aria-hidden="true"><use href="#i-check"/></svg>';
// Short, honest guidance per profile: what the illustrative demo changes and
// what it does not assess. Real profile/routing logic belongs to Member 1;
// nothing here claims fuzzy inference or clinical thresholds.
const profileGuidance = {
  wheelchair: 'In this demo, the wheelchair example may take a step-free detour, even if longer. Slope, width and surface are not assessed, and no fuzzy inference is running.',
  crutch: 'In this demo, for crutch or older users the example may avoid steps where possible and consider shelter in rain. Slope, surface and resting places are not assessed.',
  stroller: 'In this demo, the stroller example may avoid steps and stairs, even if longer. Surface and width are not assessed.',
  pedestrian: 'In this demo, the walking example may use stairs and the shorter path. Accessibility details are illustrative only.',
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
    // F1: bring the result heading, its demo limitation and the result actions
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
    clearRoute();selectEndpoints(form.start.value,form.destination.value);
  }
  form.addEventListener('change',invalidate);
  document.getElementById('swap').addEventListener('click',()=>{[form.start.value,form.destination.value]=[form.destination.value,form.start.value];invalidate();});
  form.addEventListener('submit',async event=>{
    event.preventDefault();invalidate();
    if(!validateEndpoints()){destination.focus();return;}
    const request=++generation;button.disabled=true;button.querySelector('span').textContent='Finding demo route…';result.hidden=false;empty.hidden=true;
    result.setAttribute('aria-busy','true');result.innerHTML='<div class="loading-lines">Preparing your example route…</div>';
    try{
      const route=await getDemoRoute({start:form.start.value,destination:form.destination.value,profile:form.profile.value,raining:form.rain.checked});
      if(request!==generation)return;
      if(!route.reachable){
        clearRoute();
        const reasons=(route.blockingReasons||[]).join(', ');
        result.innerHTML=`<div class="result-heading"><h2 id="result-title" tabindex="-1">No feasible route</h2><span class="sample-label">${route.engine||'Backend PoC'}</span></div><p class="route-warning"></p><div class="result-actions"><button class="text-button result-action" type="button" id="edit-route">Edit route</button><button class="text-button result-action" type="button" id="clear-route">Clear route</button></div><p class="route-reason"></p>`;
        result.querySelector('.route-warning').textContent=reasons?`Blocking constraints: ${reasons}. ${route.warning||''}`:(route.warning||'Route blocked by active accessibility constraints.');
        result.querySelector('.route-reason').textContent=route.reason;
        document.getElementById('clear-route').addEventListener('click',clearRouteAndRefocus);
        document.getElementById('edit-route').addEventListener('click',editRoute);
        document.getElementById('sheet-label').textContent='No feasible route';
        revealResult();
        return;
      }
      const coverPct=Math.round((route.coveredRatio||0)*100);
      result.innerHTML=`<div class="result-heading"><h2 id="result-title" tabindex="-1">Recommended route</h2><span class="sample-label">${route.engine||'Backend PoC'}</span></div><p class="route-warning"></p><div class="result-actions"><button class="text-button result-action" type="button" id="edit-route">Edit route</button><button class="text-button result-action" type="button" id="clear-route">Clear route</button></div><div class="route-distance">${route.distance} m<span>${route.responseTimeMs!=null?`computed in ${route.responseTimeMs} ms`:'database graph'}</span></div><div class="route-facts"><span>${icon}${route.stepFree?'Step-free route':'Steps allowed'}</span><span>${icon}${coverPct}% covered</span></div><p class="route-reason"></p>`;
      result.querySelector('.route-reason').textContent=route.reason;
      const warningEl=result.querySelector('.route-warning');
      if(route.warning){warningEl.textContent=route.warning;warningEl.hidden=false;}else{warningEl.hidden=true;}
      document.getElementById('clear-route').addEventListener('click',clearRouteAndRefocus);
      document.getElementById('edit-route').addEventListener('click',editRoute);
      showRoute(route);
      document.getElementById('sheet-label').textContent='Recommended route';
      revealResult();
    }catch(problem){if(request!==generation)return;result.hidden=true;empty.hidden=false;error.textContent=problem.message||'The route could not load. Try again.';error.hidden=false;}
    finally{if(request===generation){result.removeAttribute('aria-busy');button.disabled=false;button.querySelector('span').textContent='Find a route';}}
  });
  updateGuidance();
  selectEndpoints(form.start.value,form.destination.value);
}
