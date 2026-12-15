import { locations } from './api.js';
let map, routeLayer, markers=[], userMarker, accuracyCircle;
const status = message => { const node=document.getElementById('map-status'); node.textContent=message; node.hidden=!message; };
export function initMap() {
  if(!window.L) {
    status('The map library could not load. Check your internet connection and reload. You can still try the demo planner.');
    document.querySelectorAll('.map-controls button').forEach(button => button.disabled=true);
    return;
  }
  map=L.map('map',{zoomControl:false,scrollWheelZoom:true}).setView([1.5637,103.6378],17);
  const tiles=L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',{
    maxZoom:19,attribution:'&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors'
  }).addTo(map);
  let tileBatchFailed=false;
  tiles.on('loading',()=>{tileBatchFailed=false;});
  tiles.on('tileerror',()=>{tileBatchFailed=true;status('Some map tiles could not load. Check your connection. Demo location pins and routes are not verified campus data.');});
  tiles.on('load',()=>{if(!tileBatchFailed)status('');});
  locations.forEach(place=>{
    const marker=L.marker(place.position,{icon:placeIcon(place),title:`${place.name}: illustrative position`,alt:`${place.name}: illustrative position`}).addTo(map);
    const content=document.createElement('div');
    const title=document.createElement('strong'); title.textContent=place.name;
    const note=document.createElement('p'); note.textContent=`${place.description}. Illustrative position, not a surveyed entrance.`;
    content.append(title,note);marker.bindPopup(content);markers.push({place,marker});
  });
  document.getElementById('zoom-in').addEventListener('click',()=>map.zoomIn());
  document.getElementById('zoom-out').addEventListener('click',()=>map.zoomOut());
  document.getElementById('reset-map').addEventListener('click',fitCampus);
  new ResizeObserver(()=>map.invalidateSize()).observe(document.getElementById('map'));
  fitCampus();
}
function placeIcon(place,kind='') {
  const wrap=document.createElement('div');wrap.className=`place-marker-content ${kind}`;
  const dot=document.createElement('i');const label=document.createElement('span');label.textContent=place.name;
  wrap.append(dot,label);
  return L.divIcon({className:'place-marker',html:wrap,iconSize:[16,16],iconAnchor:[0,0]});
}
export function selectEndpoints(start,destination) {
  if(!map)return;
  markers.forEach(({place,marker})=>marker.setIcon(placeIcon(place,place.id===start?'is-start':place.id===destination?'is-destination':'')));
}
export function fitCampus(){if(map)map.fitBounds(L.latLngBounds(locations.map(p=>p.position)),{padding:[70,95],maxZoom:17,animate:false});}
export function clearRoute(){if(map&&routeLayer){map.removeLayer(routeLayer);routeLayer=null;}}
export function showRoute(result){
  if(!map)return;
  clearRoute();routeLayer=L.layerGroup().addTo(map);
  L.polyline(result.points,{color:'#fff',weight:10,opacity:1}).addTo(routeLayer);
  L.polyline(result.points,{color:'#76243c',weight:5,opacity:1,lineCap:'round'}).addTo(routeLayer);
  if(result.covered)L.polyline(result.points.slice(1,4),{color:'#277464',weight:5,dashArray:'8 5'}).addTo(routeLayer);
  map.fitBounds(L.latLngBounds(result.points),{padding:[70,100],maxZoom:18,animate:!matchMedia('(prefers-reduced-motion: reduce)').matches});
}
export function showUserLocation(latitude,longitude,accuracy){
  if(!map)return;
  const point=[latitude,longitude];
  if(!userMarker){userMarker=L.circleMarker(point,{radius:7,color:'#fff',weight:3,fillColor:'#286ea9',fillOpacity:1}).bindPopup('Your device location. Accuracy varies.').addTo(map);accuracyCircle=L.circle(point,{radius:accuracy,color:'#286ea9',weight:1,fillOpacity:.08}).addTo(map);}
  else {userMarker.setLatLng(point);accuracyCircle.setLatLng(point).setRadius(accuracy);}
}
export function clearUserLocation(){if(map&&userMarker){map.removeLayer(userMarker);map.removeLayer(accuracyCircle);userMarker=null;accuracyCircle=null;}}
