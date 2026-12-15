import {showUserLocation,clearUserLocation} from './map.js';
export function initGeolocation(){
  const button=document.getElementById('use-location'),label=button.querySelector('span'),status=document.getElementById('location-status');
  let watch=null;
  function message(text){status.textContent=text;status.hidden=false;}
  function stop(){if(watch!==null)navigator.geolocation.clearWatch(watch);watch=null;label.textContent='Show my location';button.setAttribute('aria-pressed','false');clearUserLocation();}
  button.setAttribute('aria-pressed','false');
  button.addEventListener('click',()=>{
    if(watch!==null){stop();message('Location tracking stopped. Choose your starting point manually.');return;}
    if(!navigator.geolocation||!window.isSecureContext){message('Location is unavailable here. Use HTTPS or localhost, or select your starting point manually.');return;}
    message('Waiting for location permission. Your selected starting point will stay unchanged.');
    label.textContent='Stop location tracking';button.setAttribute('aria-pressed','true');
    watch=navigator.geolocation.watchPosition(position=>{
      showUserLocation(position.coords.latitude,position.coords.longitude,position.coords.accuracy);
      message(`Device accuracy: about ${Math.round(position.coords.accuracy)} m. Marker only; choose your starting point manually. Location is not saved.`);
    },error=>{
      stop();message(error.code===1?'Location permission was denied. Select your starting point manually.':error.code===3?'Location timed out. Try again outdoors, or select your starting point manually.':'Your location is unavailable. Select your starting point manually.');
    },{enableHighAccuracy:true,timeout:15000,maximumAge:3000});
  });
  document.addEventListener('visibilitychange',()=>{if(document.hidden&&watch!==null){stop();message('Tracking stopped while the app was hidden. Start it again when needed.');}});
  window.addEventListener('pagehide',stop);
}
