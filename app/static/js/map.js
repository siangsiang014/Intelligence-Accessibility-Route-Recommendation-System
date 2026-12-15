import { locations, locationLabel } from './api.js';
let map, routeLayer, markers=[], userMarker, accuracyCircle, mapAvailable=false, selectedStart='', selectedDest='';
const status = message => { const node=document.getElementById('map-status'); node.textContent=message; node.hidden=!message; };
// Location controls ask this before requesting a position they cannot draw.
export function isMapAvailable(){ return mapAvailable; }
export function initMap() {
  if(!window.L) {
    mapAvailable=false;
    status('The map library could not load. Check your internet connection and reload. You can still try the demo planner and choose your starting point manually.');
    document.querySelectorAll('.map-controls button').forEach(button => button.disabled=true);
    document.body.classList.add('map-unavailable');
    document.getElementById('map')?.setAttribute('aria-label','Campus map unavailable. Manual starting point selection is still available in the planner.');
    return false;
  }
  mapAvailable=true;
  map=L.map('map',{zoomControl:false,scrollWheelZoom:true}).setView([1.5637,103.6378],17);
  const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
    maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
  }).addTo(map);
  let tileBatchFailed=false;
  tiles.on('loading',()=>{tileBatchFailed=false;});
  tiles.on('tileerror',()=>{tileBatchFailed=true;status('Some map tiles could not load. Check your connection. Demo location pins and routes are not verified campus data.');});
  tiles.on('load',()=>{if(!tileBatchFailed)status('');});
  locations.forEach(place=>{
    const marker=L.marker(place.position,{icon:placeIcon(place),title:`${locationLabel(place)}: illustrative position`,alt:`${locationLabel(place)}: illustrative position`}).addTo(map);
    const content=document.createElement('div');
    const title=document.createElement('strong'); title.textContent=place.name;
    const note=document.createElement('p'); note.textContent=`${place.description}. Illustrative position, not a surveyed entrance.`;
    content.append(title,note);marker.bindPopup(content);markers.push({place,marker});
  });
  document.getElementById('zoom-in').addEventListener('click',()=>map.zoomIn());
  document.getElementById('zoom-out').addEventListener('click',()=>map.zoomOut());
  document.getElementById('reset-map').addEventListener('click',fitCampus);
  new ResizeObserver(()=>map.invalidateSize()).observe(document.getElementById('map'));
  // On small maps the open legend would cover markers (and their 44px
  // targets); start it collapsed there -- its summary stays tappable.
  if(document.getElementById('map').clientWidth<560)document.querySelector('.map-legend')?.removeAttribute('open');
  // Label side depends on where the dot sits after a pan/zoom (see placeIcon).
  map.on('zoomend moveend',refreshMarkerIcons);
  fitCampus();refreshMarkerIcons();
  return true;
}
function labelFlipped(place){
  if(!map)return false;
  const size=map.getSize(),point=map.latLngToContainerPoint(place.position);
  // Labels run right from the dot. Near the right edge, in the floating
  // controls' band, a long label slides underneath them (the residual
  // 360px overlap from F11) -- flip those labels to the dot's left instead.
  // refreshMarkerIcons re-evaluates this after pan/zoom. But do not flip
  // into the legend: a bottom-left dot (e.g. UTM Digital) keeps its label
  // on the right, where the narrow-map wrapping keeps it clear as well.
  if(point.x<=size.x-230||point.y<=size.y-300)return false;
  const legend=document.querySelector('.map-legend'),box=document.getElementById('map');
  if(legend&&box){
    const lr=legend.getBoundingClientRect(),br=box.getBoundingClientRect();
    const lx=lr.left-br.left,ly=lr.top-br.top;
    if(point.x<lx+lr.width+8&&point.x>lx-170&&point.y>ly-14&&point.y<ly+lr.height+14)return false;
  }
  return true;
}
function placeIcon(place,kind='') {
  const flipped=labelFlipped(place);
  const wrap=document.createElement('div');wrap.className=`place-marker-content ${kind}${flipped?' is-flipped':''}`;
  const dot=document.createElement('i');const label=document.createElement('span');label.textContent=place.name;
  wrap.append(dot,label);
  // 44x44 interaction target centred on the (unchanged) visual dot inside
  // .place-marker-content, so the dot stays small while taps and keyboard
  // focus get a full-size target. Anchor is the dot centre within that box
  // (right-of-centre when the label is flipped to the dot's left).
  return L.divIcon({className:'place-marker',html:wrap,iconSize:[44,44],iconAnchor:flipped?[29,22]:[15,22]});
}
function refreshMarkerIcons(){
  markers.forEach(({place,marker})=>marker.setIcon(placeIcon(place,place.id===selectedStart?'is-start':place.id===selectedDest?'is-destination':'')));
}
export function selectEndpoints(start,destination) {
  selectedStart=start;selectedDest=destination;
  if(!map)return;
  refreshMarkerIcons();
}
export function fitCampus(){
  if(!map)return;
  // On phone-width maps the desktop padding crowds every marker under the
  // legend; use a tighter fit there so labels stay spread and tappable.
  const tight=document.getElementById('map').clientWidth<560;
  // Extra bottom room lifts southern markers clear of the legend -- but on
  // the shortest maps that would crush the fit, so only when height allows.
  const bottomPad=map.getSize().y<300?64:112;
  map.fitBounds(L.latLngBounds(locations.map(p=>p.position)),tight
    ?{paddingTopLeft:[28,80],paddingBottomRight:[64,bottomPad],maxZoom:17,animate:false}
    :{padding:[70,95],maxZoom:17,animate:false});
}
export function clearRoute(){if(map&&routeLayer){map.removeLayer(routeLayer);routeLayer=null;}}
export function showRoute(result){
  if(!map)return;
  clearRoute();routeLayer=L.layerGroup().addTo(map);
  L.polyline(result.points,{color:'#fff',weight:10,opacity:1}).addTo(routeLayer);
  L.polyline(result.points,{color:'#76243c',weight:5,opacity:1,lineCap:'round'}).addTo(routeLayer);
  if(result.covered)L.polyline(result.points.slice(1,4),{color:'#277464',weight:5,dashArray:'8 5'}).addTo(routeLayer);
  // Keep both endpoint markers clear of the floating map controls/legend.
  const tight=document.getElementById('map').clientWidth<560;
  const bottomPad=map.getSize().y<300?64:112;
  map.fitBounds(L.latLngBounds(result.points),tight
    ?{paddingTopLeft:[36,56],paddingBottomRight:[64,bottomPad],maxZoom:18,animate:!matchMedia('(prefers-reduced-motion: reduce)').matches}
    :{padding:[90,130],maxZoom:18,animate:!matchMedia('(prefers-reduced-motion: reduce)').matches});
}
export function showUserLocation(latitude,longitude,accuracy){
  if(!mapAvailable||!map)return false;
  const point=[latitude,longitude];
  if(!userMarker){userMarker=L.circleMarker(point,{radius:7,color:'#fff',weight:3,fillColor:'#286ea9',fillOpacity:1}).bindPopup('Your device location. Accuracy varies.').addTo(map);accuracyCircle=L.circle(point,{radius:accuracy,color:'#286ea9',weight:1,fillOpacity:.08}).addTo(map);}
  else {userMarker.setLatLng(point);accuracyCircle.setLatLng(point).setRadius(accuracy);}
  return true;
}
export function clearUserLocation(){if(map&&userMarker){map.removeLayer(userMarker);map.removeLayer(accuracyCircle);userMarker=null;accuracyCircle=null;}}
