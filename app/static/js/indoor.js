// Modular 2D Indoor Navigation Viewer (Option A: Leaflet L.CRS.Simple floorplans)
// Supports:
// 1. Manual building & floor switching (Aras 1 - Aras 5 for N28 & N28A).
// 2. Empty-node pre-survey mode (clean floorplan browsing before field survey).
// 3. Forward-compatible indoor node markers (lift, stairs, entrance, room),
//    corridor edges, endpoint selection, and cross-floor lift/stair guidance.
// 4. Optional foreground GPS geofencing with hysteresis & manual override.

import { request } from './api.js';
import { getOutdoorMap } from './map.js';

const ENTER_BUFFER_M = 8.0;
const EXIT_BUFFER_M = 16.0;
const MAX_GEOFENCE_ACCURACY_M = 30.0;
const REQUIRED_CONSECUTIVE_FIXES = 2;

let catalogById = new Map();
let poiByBuildingId = new Map();
let indoorMap = null;
let imageOverlay = null;
let graphLayer = null;
let routeOverlayLayer = null;
let outdoorFootprintLayer = null;
let footprintPolygons = new Map();

let activeBuildingId = null;
let activeLevel = 1;
let isIndoorOpen = false;
let isIndoorExpanded = false;
let activeRoute = null;
let endpointSelectCallback = null;

// Interactive POI hover & search state
let activePoiFilter = 'all';
let activePoiSearch = '';
let highlightedPoiId = null;
let hoveredPoiNode = null;
let pinnedPoiNode = null;

const POI_CATEGORY_META = {
  lab: { label: 'Teaching / Research Lab', short: 'Labs', color: '#76243c', bg: '#fcf5f7' },
  lecture: { label: 'Lecture / Tutorial Room', short: 'Lecture', color: '#6d3b96', bg: '#f8f4fc' },
  office: { label: 'Office / Staff', short: 'Offices', color: '#2c5282', bg: '#f2f6fb' },
  facility: { label: 'Facility / Common', short: 'Facility', color: '#277464', bg: '#f1faf8' },
  toilet: { label: 'Toilet / OKU', short: 'OKU / WC', color: '#0e7490', bg: '#f0fafc' },
  lift: { label: 'Lift', short: 'Lift', color: '#1f5f8b', bg: '#f2f8fd' },
  stairs: { label: 'Stairs', short: 'Stairs', color: '#8a5a10', bg: '#fff9ee' },
  entrance: { label: 'Entrance / Exit', short: 'Entrance', color: '#276345', bg: '#f1faf4' },
};

const POI_FILTER_CHIPS = [
  { key: 'all', label: 'All', color: '#76243c' },
  { key: 'lab', label: 'Labs', color: '#76243c' },
  { key: 'lecture', label: 'Lecture', color: '#6d3b96' },
  { key: 'office', label: 'Offices', color: '#2c5282' },
  { key: 'toilet', label: 'OKU / Toilet', color: '#0e7490' },
  { key: 'lift', label: 'Lift', color: '#1f5f8b' },
];

const WHEELCHAIR_BADGE_MAP = {
  yes: { label: 'Wheelchair step-free', cls: 'is-good' },
  partial: { label: 'Partial / ramp assist', cls: 'is-warn' },
  no: { label: 'Not step-free', cls: 'is-bad' },
};

// Geofencing state (foreground browser-only, never stored or sent to server)
let currentGeofenceBuilding = null;
let manualDismissedBuilding = null;
let pendingCandidate = null;
let pendingCount = 0;

function haversineMeters(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = d => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function pointInPolygon(lat, lon, polygon) {
  if (!Array.isArray(polygon) || polygon.length < 3) return false;
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [yi, xi] = polygon[i];
    const [yj, xj] = polygon[j];
    const intersect =
      yi > lat !== yj > lat &&
      lon < ((xj - xi) * (lat - yi)) / (yj - yi || 1e-12) + xi;
    if (intersect) inside = !inside;
  }
  return inside;
}

function distanceToSegmentMeters(lat, lon, lat1, lon1, lat2, lon2) {
  const cosLat = Math.cos((lat * Math.PI) / 180);
  const px = lon * cosLat;
  const py = lat;
  const x1 = lon1 * cosLat;
  const y1 = lat1;
  const x2 = lon2 * cosLat;
  const y2 = lat2;
  const dx = x2 - x1;
  const dy = y2 - y1;
  const lenSq = dx * dx + dy * dy;
  let t = lenSq > 0 ? ((px - x1) * dx + (py - y1) * dy) / lenSq : 0;
  t = Math.max(0, Math.min(1, t));
  const nearLat = y1 + t * dy;
  const nearLon = (x1 + t * dx) / (cosLat || 1);
  return haversineMeters(lat, lon, nearLat, nearLon);
}

export function signedPolygonDistanceMeters(lat, lon, polygon) {
  if (!Array.isArray(polygon) || polygon.length < 3) return Infinity;
  let minEdgeDist = Infinity;
  for (let i = 0; i < polygon.length; i++) {
    const [lat1, lon1] = polygon[i];
    const [lat2, lon2] = polygon[(i + 1) % polygon.length];
    const d = distanceToSegmentMeters(lat, lon, lat1, lon1, lat2, lon2);
    if (d < minEdgeDist) minEdgeDist = d;
  }
  return pointInPolygon(lat, lon, polygon) ? -minEdgeDist : minEdgeDist;
}

function pixelToSimpleLatLng(x, y, imageHeight) {
  return [imageHeight - y, x];
}

function roleIconSvg(role) {
  switch (role) {
    case 'lab':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/></svg>';
    case 'lecture':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M2 7l10-4 10 4-10 4-10-4Z"/><path d="M6 9v6c0 1.7 2.7 3 6 3s6-1.3 6-3V9"/></svg>';
    case 'office':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="7" width="16" height="13" rx="2"/><path d="M9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M4 13h16"/></svg>';
    case 'toilet':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="8" cy="5.5" r="2"/><path d="M6 10h4v5H9v5H7v-5H6z"/><circle cx="16.5" cy="5.5" r="2"/><path d="M14.5 10h4l1 5h-1.5v5h-3v-5H13.5z"/></svg>';
    case 'lift':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="m9 10 3-3 3 3M9 14l3 3 3-3"/></svg>';
    case 'stairs':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19h4v-4h4v-4h4V7h4"/></svg>';
    case 'entrance':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h5v16h-5M4 12h11m-4-4 4 4-4 4"/></svg>';
    case 'ramp':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18 21 8v10H3Z"/></svg>';
    default:
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/></svg>';
  }
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function getBuildingPoiNodes(buildingId) {
  const dir = poiByBuildingId.get(String(buildingId || '').toUpperCase());
  return Array.isArray(dir?.nodes) ? dir.nodes : [];
}

function positionIndoorHoverCard(node) {
  const card = document.getElementById('indoor-hover-card');
  const view = document.getElementById('indoor-view');
  const floor = getActiveFloor();
  if (!card || !view || !indoorMap || !floor || !node) return;

  const pos = pixelToSimpleLatLng(node.indoor_x, node.indoor_y, floor.height);
  const pt = indoorMap.latLngToContainerPoint(pos);
  const viewW = view.clientWidth || 800;
  const viewH = view.clientHeight || 600;
  const cardW = card.offsetWidth || 276;
  const cardH = card.offsetHeight || 110;

  let left = pt.x - cardW / 2;
  left = Math.max(14, Math.min(viewW - cardW - 14, left));

  let top = pt.y - cardH - 18;
  if (top < 78) {
    top = Math.min(viewH - cardH - 14, pt.y + 20);
  }
  card.style.transform = `translate3d(${Math.round(left)}px, ${Math.round(top)}px, 0)`;
}

function isSelectableEndpointId(nodeId) {
  if (!nodeId || !endpointSelectCallback) return false;
  const startSelect = document.getElementById('start');
  if (!startSelect) return false;
  return [...startSelect.options].some(opt => opt.value === nodeId);
}

function showIndoorHoverCard(node, { pinned = false } = {}) {
  const card = document.getElementById('indoor-hover-card');
  if (!card || !node) return;

  hoveredPoiNode = node;
  if (pinned) pinnedPoiNode = node;

  const cat = POI_CATEGORY_META[node.category] || POI_CATEGORY_META.facility;
  const wc = WHEELCHAIR_BADGE_MAP[node.wheelchair_access] || null;
  const tags = Array.isArray(node.tags) ? node.tags : [];
  const canSelectEndpoint = pinned && isSelectableEndpointId(node.node_id);

  card.style.setProperty('--card-accent', cat.color);
  card.classList.toggle('is-pinned', Boolean(pinned));

  const badgesHtml = [
    wc ? `<span class="ihc-badge ${wc.cls}">${escapeHtml(wc.label)}</span>` : '',
    ...tags.map(t => `<span class="ihc-badge">${escapeHtml(t)}</span>`),
  ]
    .filter(Boolean)
    .join('');

  card.innerHTML = `
    <div class="ihc-top">
      <span class="ihc-cat">${escapeHtml(cat.label)}</span>
      ${node.room_code ? `<span class="ihc-code">${escapeHtml(node.room_code)}</span>` : ''}
    </div>
    <div class="ihc-name">${escapeHtml(node.name || node.node_id)}</div>
    <div class="ihc-floor">Block ${escapeHtml(activeBuildingId || 'N28A')} · Aras ${Number(node.level)}</div>
    ${node.description ? `<div class="ihc-desc">${escapeHtml(node.description)}</div>` : ''}
    ${badgesHtml ? `<div class="ihc-meta">${badgesHtml}</div>` : ''}
    ${node.open_hours ? `<div class="ihc-hours">Hours: ${escapeHtml(node.open_hours)}</div>` : ''}
  `;

  if (canSelectEndpoint) {
    const actions = document.createElement('div');
    actions.className = 'indoor-popup-actions';
    const setStart = document.createElement('button');
    setStart.type = 'button';
    setStart.className = 'indoor-popup-btn';
    setStart.textContent = 'Set as start';
    setStart.addEventListener('click', evt => {
      evt.stopPropagation();
      endpointSelectCallback('start', node.node_id);
      hideIndoorHoverCard({ force: true });
    });
    const setDest = document.createElement('button');
    setDest.type = 'button';
    setDest.className = 'indoor-popup-btn';
    setDest.textContent = 'Set as destination';
    setDest.addEventListener('click', evt => {
      evt.stopPropagation();
      endpointSelectCallback('destination', node.node_id);
      hideIndoorHoverCard({ force: true });
    });
    actions.append(setStart, setDest);
    card.append(actions);
  }

  card.hidden = false;
  positionIndoorHoverCard(node);
}

function hideIndoorHoverCard({ force = false } = {}) {
  if (!force && pinnedPoiNode) return;
  hoveredPoiNode = null;
  if (force) pinnedPoiNode = null;
  const card = document.getElementById('indoor-hover-card');
  if (card) card.hidden = true;
}

function renderPoiFilterStrip() {
  const host = document.getElementById('indoor-filter-strip');
  if (!host) return;
  host.innerHTML = '';
  for (const chip of POI_FILTER_CHIPS) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'indoor-filter-pill';
    btn.setAttribute('aria-pressed', String(activePoiFilter === chip.key));
    btn.innerHTML =
      chip.key === 'all'
        ? escapeHtml(chip.label)
        : `<span class="indoor-filter-dot" style="background:${chip.color}"></span>${escapeHtml(chip.label)}`;
    btn.addEventListener('click', () => {
      activePoiFilter = chip.key;
      renderPoiFilterStrip();
      const floor = getActiveFloor();
      if (floor) renderFloorGraphAndRoute(floor);
      renderIndoorSearchResults();
    });
    host.append(btn);
  }
}

function renderPoiLegend() {
  const legendEl = document.getElementById('indoor-poi-legend');
  const gridEl = document.getElementById('indoor-poi-legend-grid');
  const hasPoi = getBuildingPoiNodes(activeBuildingId).length > 0;
  if (legendEl) legendEl.hidden = !hasPoi;
  if (!gridEl || !hasPoi || gridEl.childElementCount > 0) return;

  for (const meta of Object.values(POI_CATEGORY_META)) {
    const item = document.createElement('div');
    item.className = 'indoor-poi-legend-item';
    item.innerHTML = `<span class="indoor-poi-legend-dot" style="background:${meta.color}"></span><span>${escapeHtml(meta.short)}</span>`;
    gridEl.append(item);
  }
}

function focusPoiNode(node) {
  if (!node) return;
  highlightedPoiId = node.node_id;
  if (Number(node.level) !== Number(activeLevel)) {
    activeLevel = Number(node.level);
    renderActiveIndoorState({ refit: false });
  } else {
    const floor = getActiveFloor();
    if (floor) renderFloorGraphAndRoute(floor);
  }
  const floor = getActiveFloor();
  if (indoorMap && floor) {
    const targetLatLng = pixelToSimpleLatLng(node.indoor_x, node.indoor_y, floor.height);
    const nextZoom = Math.max(indoorMap.getZoom(), 0.25);
    indoorMap.setView(targetLatLng, nextZoom, { animate: false });
    requestAnimationFrame(() => showIndoorHoverCard(node, { pinned: true }));
  }
}

function renderIndoorSearchResults() {
  const resultsEl = document.getElementById('indoor-search-results');
  const clearBtn = document.getElementById('indoor-search-clear');
  if (!resultsEl) return;

  const q = activePoiSearch.trim().toLowerCase();
  if (clearBtn) clearBtn.hidden = !q;

  if (!q) {
    resultsEl.hidden = true;
    resultsEl.innerHTML = '';
    return;
  }

  const allNodes = getBuildingPoiNodes(activeBuildingId);
  const matches = allNodes
    .filter(n => {
      if (activePoiFilter !== 'all' && n.category !== activePoiFilter) return false;
      const hay = `${n.name || ''} ${n.room_code || ''} ${n.description || ''} ${n.category || ''} aras ${n.level}`.toLowerCase();
      return hay.includes(q);
    })
    .sort((a, b) => Number(a.level) - Number(b.level) || (a.name || '').localeCompare(b.name || ''))
    .slice(0, 14);

  resultsEl.innerHTML = '';
  if (!matches.length) {
    const empty = document.createElement('li');
    empty.className = 'indoor-search-empty';
    empty.textContent = `No rooms found matching "${activePoiSearch.trim()}"`;
    resultsEl.append(empty);
  } else {
    for (const n of matches) {
      const cat = POI_CATEGORY_META[n.category] || POI_CATEGORY_META.facility;
      const li = document.createElement('li');
      li.className = 'indoor-search-item';
      li.setAttribute('role', 'option');
      li.tabIndex = 0;
      li.innerHTML = `
        <div class="indoor-search-item-main">
          <div class="indoor-search-item-name">
            <span class="indoor-poi-legend-dot" style="background:${cat.color}"></span>
            <span class="txt">${escapeHtml(n.name || n.node_id)}</span>
          </div>
          <span class="indoor-search-item-sub">${escapeHtml(
            [n.room_code, n.description || cat.label].filter(Boolean).join(' · ')
          )}</span>
        </div>
        <span class="indoor-search-floor-tag">Aras ${Number(n.level)}</span>
      `;
      const pick = () => {
        resultsEl.hidden = true;
        focusPoiNode(n);
      };
      li.addEventListener('click', pick);
      li.addEventListener('keydown', evt => {
        if (evt.key === 'Enter' || evt.key === ' ') {
          evt.preventDefault();
          pick();
        }
      });
      resultsEl.append(li);
    }
  }
  resultsEl.hidden = false;
}

function renderOutdoorBuildingFootprints() {
  const outMap = getOutdoorMap();
  if (!outMap || !window.L || !catalogById.size) return;
  if (!outdoorFootprintLayer) {
    outdoorFootprintLayer = L.layerGroup().addTo(outMap);
  }
  outdoorFootprintLayer.clearLayers();
  footprintPolygons.clear();

  for (const bldg of catalogById.values()) {
    if (!Array.isArray(bldg.geofence) || bldg.geofence.length < 3) continue;
    const isSelected = isIndoorOpen && activeBuildingId === bldg.building_id;
    const poly = L.polygon(bldg.geofence, {
      color: '#76243c',
      weight: isSelected ? 2.4 : 1.4,
      opacity: isSelected ? 0.95 : 0.5,
      dashArray: isSelected ? null : '4 4',
      fillColor: '#76243c',
      fillOpacity: isSelected ? 0.14 : 0.04,
    }).addTo(outdoorFootprintLayer);

    const poiCount = getBuildingPoiNodes(bldg.building_id).length;
    const tipText =
      poiCount > 0
        ? `Block ${bldg.name} · Interactive floorplan (${poiCount} rooms)`
        : `Block ${bldg.name} · 2D floorplan`;
    poly.bindTooltip(tipText, {
      sticky: true,
      direction: 'top',
      offset: [0, -6],
      className: 'bldg-footprint-tip',
    });

    poly.on('mouseover', () => {
      if (!(isIndoorOpen && activeBuildingId === bldg.building_id)) {
        poly.setStyle({ weight: 2, opacity: 0.9, dashArray: null, fillOpacity: 0.12 });
      }
    });
    poly.on('mouseout', () => {
      const openNow = isIndoorOpen && activeBuildingId === bldg.building_id;
      poly.setStyle({
        weight: openNow ? 2.4 : 1.4,
        opacity: openNow ? 0.95 : 0.5,
        dashArray: openNow ? null : '4 4',
        fillOpacity: openNow ? 0.14 : 0.04,
      });
    });
    poly.on('click', () => {
      manualDismissedBuilding = null;
      openIndoorBuilding(bldg.building_id, preferredEntryLevel(bldg.building_id));
    });

    footprintPolygons.set(bldg.building_id, poly);
  }
}

function showOutdoorBanner(text) {
  const node = document.getElementById('map-status');
  if (!node) return;
  node.textContent = text;
  node.hidden = !text;
}

function routeFloorsForBuilding(buildingId) {
  const levels = new Set();
  const indoor = activeRoute?.indoor;
  if (!indoor) return levels;
  for (const seg of indoor.segments || []) {
    if (seg.mode === 'indoor' && seg.building_id === buildingId) {
      levels.add(Number(seg.level));
    }
  }
  for (const tr of indoor.floor_transitions || []) {
    if (tr.building_id === buildingId) {
      levels.add(Number(tr.from_level));
      levels.add(Number(tr.to_level));
    }
  }
  return levels;
}

function preferredEntryLevel(buildingId) {
  const indoor = activeRoute?.indoor;
  if (indoor) {
    const firstSeg = (indoor.segments || []).find(
      s => s.mode === 'indoor' && s.building_id === buildingId
    );
    if (firstSeg) return Number(firstSeg.level);
    const firstTr = (indoor.floor_transitions || []).find(
      t => t.building_id === buildingId
    );
    if (firstTr) return Number(firstTr.from_level);
  }
  return catalogById.get(buildingId)?.default_level || 1;
}

function ensureIndoorMap() {
  if (indoorMap || !window.L) return indoorMap;
  const container = document.getElementById('indoor-map');
  if (!container) return null;

  indoorMap = L.map(container, {
    crs: L.CRS.Simple,
    minZoom: -2,
    maxZoom: 2.5,
    zoomSnap: 0.25,
    zoomDelta: 0.5,
    zoomControl: false,
    attributionControl: false,
  });
  graphLayer = L.layerGroup().addTo(indoorMap);
  routeOverlayLayer = L.layerGroup().addTo(indoorMap);

  document.getElementById('indoor-zoom-in')?.addEventListener('click', () => indoorMap.zoomIn());
  document.getElementById('indoor-zoom-out')?.addEventListener('click', () => indoorMap.zoomOut());
  document.getElementById('indoor-fit')?.addEventListener('click', fitActiveFloorplan);

  indoorMap.on('move zoom', () => {
    if (hoveredPoiNode) positionIndoorHoverCard(hoveredPoiNode);
  });
  indoorMap.on('click', () => {
    if (pinnedPoiNode || highlightedPoiId) {
      highlightedPoiId = null;
      hideIndoorHoverCard({ force: true });
      const floor = getActiveFloor();
      if (floor && getBuildingPoiNodes(activeBuildingId).length > 0) {
        renderFloorGraphAndRoute(floor);
      }
    }
    const resultsEl = document.getElementById('indoor-search-results');
    if (resultsEl) resultsEl.hidden = true;
  });

  new ResizeObserver(() => {
    if (isIndoorOpen && indoorMap) indoorMap.invalidateSize();
  }).observe(container);

  return indoorMap;
}

function getActiveFloor() {
  const bldg = catalogById.get(activeBuildingId);
  if (!bldg) return null;
  return bldg.floors.find(f => Number(f.level) === Number(activeLevel)) || bldg.floors[0];
}

export function fitActiveFloorplan() {
  const floor = getActiveFloor();
  if (!indoorMap || !floor) return;
  const bounds = [
    [0, 0],
    [floor.height, floor.width],
  ];
  indoorMap.fitBounds(bounds, {
    paddingTopLeft: [40, 74],
    paddingBottomRight: [76, 48],
    animate: false,
  });
}

function renderLauncherButtons() {
  const launcher = document.getElementById('indoor-launcher');
  const host = document.getElementById('indoor-launcher-buttons');
  const campusBtn = document.getElementById('indoor-back');
  if (!host) return;
  host.innerHTML = '';
  const hasCatalog = catalogById.size > 0;
  if (launcher) launcher.hidden = !hasCatalog;
  if (!hasCatalog) return;

  if (campusBtn) {
    campusBtn.classList.toggle('is-open', !isIndoorOpen);
    campusBtn.setAttribute('aria-pressed', String(!isIndoorOpen));
    campusBtn.textContent = isIndoorOpen ? '← Campus' : 'Campus';
  }

  const involved = new Set(activeRoute?.indoor?.involved_buildings || []);
  for (const bldg of catalogById.values()) {
    const isCurrentOpen = isIndoorOpen && activeBuildingId === bldg.building_id;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = [
      'indoor-pill-btn',
      involved.has(bldg.building_id) ? 'has-route' : '',
      isCurrentOpen ? 'is-open' : '',
    ]
      .filter(Boolean)
      .join(' ');
    btn.textContent = bldg.name;
    btn.title = isCurrentOpen
      ? `Viewing Block ${bldg.name} (click to return to campus map)`
      : `View Block ${bldg.name} 2D indoor floorplan`;
    btn.setAttribute('aria-pressed', String(isCurrentOpen));
    btn.setAttribute('aria-label', btn.title);
    btn.addEventListener('click', () => {
      if (isIndoorOpen && activeBuildingId === bldg.building_id) {
        closeIndoorView({ manual: true });
        return;
      }
      manualDismissedBuilding = null;
      openIndoorBuilding(bldg.building_id, preferredEntryLevel(bldg.building_id));
    });
    host.append(btn);
  }
  renderOutdoorBuildingFootprints();
}

function renderBuildingTabs() {
  const tabsHost = document.getElementById('indoor-building-tabs');
  if (!tabsHost) return;
  tabsHost.innerHTML = '';
  for (const bldg of catalogById.values()) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'indoor-bldg-tab';
    btn.textContent = bldg.name;
    btn.setAttribute('aria-pressed', String(bldg.building_id === activeBuildingId));
    btn.addEventListener('click', () => {
      if (bldg.building_id === activeBuildingId) return;
      openIndoorBuilding(bldg.building_id, preferredEntryLevel(bldg.building_id));
    });
    tabsHost.append(btn);
  }
}

function renderFloorSwitcher() {
  const host = document.getElementById('indoor-floors-list');
  const bldg = catalogById.get(activeBuildingId);
  if (!host || !bldg) return;
  host.innerHTML = '';
  const routeLevels = routeFloorsForBuilding(bldg.building_id);
  const bldgPois = getBuildingPoiNodes(bldg.building_id);
  const floorsTopDown = [...bldg.floors].sort((a, b) => b.level - a.level);

  for (const floor of floorsTopDown) {
    const floorPoiCount = bldgPois.filter(n => Number(n.level) === Number(floor.level)).length;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'indoor-floor-btn';
    btn.title =
      floorPoiCount > 0
        ? `${bldg.name} · ${floor.label} (${floorPoiCount} rooms)`
        : `${bldg.name} · ${floor.label}`;
    btn.setAttribute('aria-pressed', String(Number(floor.level) === Number(activeLevel)));
    btn.setAttribute(
      'aria-label',
      `${bldg.name} ${floor.label}${floorPoiCount > 0 ? `, ${floorPoiCount} rooms` : ''}${routeLevels.has(floor.level) ? ' (on active route)' : ''}`
    );
    const label = document.createElement('span');
    label.textContent = String(floor.level);
    btn.append(label);
    if (routeLevels.has(Number(floor.level))) {
      const dot = document.createElement('span');
      dot.className = 'indoor-floor-dot';
      btn.append(dot);
    }
    btn.addEventListener('click', () => selectIndoorFloor(floor.level));
    host.append(btn);
  }
}

function renderFloorGraphAndRoute(floor) {
  if (!indoorMap || !graphLayer || !routeOverlayLayer) return;
  graphLayer.clearLayers();
  routeOverlayLayer.clearLayers();

  const H = floor.height;
  const indoor = activeRoute?.indoor;
  const routeNodeSet = new Set(activeRoute?.node_ids || []);
  const transferNodeIds = new Set();
  for (const tr of indoor?.floor_transitions || []) {
    if (tr.building_id === activeBuildingId) {
      if (Number(tr.from_level) === Number(floor.level)) transferNodeIds.add(tr.from_node);
      if (Number(tr.to_level) === Number(floor.level)) transferNodeIds.add(tr.to_node);
    }
  }

  // Base corridor network on this floor (subtle dashed grey when surveyed edges exist)
  for (const edge of floor.edges || []) {
    const pts = [
      pixelToSimpleLatLng(edge.from_indoor[0], edge.from_indoor[1], H),
      pixelToSimpleLatLng(edge.to_indoor[0], edge.to_indoor[1], H),
    ];
    L.polyline(pts, {
      color: edge.is_blocked || !edge.in_service ? '#b44' : '#8d959e',
      weight: 2.5,
      opacity: 0.65,
      dashArray: edge.is_blocked ? '4 6' : '3 5',
    }).addTo(graphLayer);
  }

  // Active route segments on this exact building + floor
  const matchingSegments = (indoor?.segments || []).filter(
    seg =>
      seg.mode === 'indoor' &&
      seg.building_id === activeBuildingId &&
      Number(seg.level) === Number(floor.level) &&
      Array.isArray(seg.indoor_points) &&
      seg.indoor_points.length >= 1
  );
  for (const seg of matchingSegments) {
    const latLngs = seg.indoor_points.map(([x, y]) => pixelToSimpleLatLng(x, y, H));
    if (latLngs.length >= 2) {
      L.polyline(latLngs, { color: '#ffffff', weight: 10, opacity: 1 }).addTo(routeOverlayLayer);
      L.polyline(latLngs, {
        color: '#76243c',
        weight: 5,
        opacity: 1,
        lineCap: 'round',
        lineJoin: 'round',
      }).addTo(routeOverlayLayer);
    }
  }

  // Interactive room directory mode (e.g. Block N28A 154 surveyed room POIs)
  // Coexists with routed `floor.nodes` below by deduplicating rendered `node_id`s.
  const startVal = document.getElementById('start')?.value;
  const destVal = document.getElementById('destination')?.value;
  const renderedPoiNodeIds = new Set();
  const allBuildingPois = getBuildingPoiNodes(activeBuildingId);
  if (allBuildingPois.length > 0) {
    const floorPois = allBuildingPois.filter(n => Number(n.level) === Number(floor.level));
    for (const poi of floorPois) {
      renderedPoiNodeIds.add(poi.node_id);
      const cat = POI_CATEGORY_META[poi.category] || POI_CATEGORY_META.facility;
      const pos = pixelToSimpleLatLng(poi.indoor_x, poi.indoor_y, H);
      const isHighlighted = highlightedPoiId === poi.node_id;
      const isTransfer = transferNodeIds.has(poi.node_id);
      const isEndpoint = poi.node_id === startVal || poi.node_id === destVal;
      const isDimmed = activePoiFilter !== 'all' && poi.category !== activePoiFilter;

      const pin = document.createElement('div');
      pin.className = [
        'indoor-poi-pin',
        isHighlighted ? 'is-highlighted' : '',
        isTransfer ? 'is-transfer' : '',
        isEndpoint ? 'is-endpoint' : '',
        isDimmed ? 'is-dimmed' : '',
      ]
        .filter(Boolean)
        .join(' ');
      pin.style.setProperty('--poi-color', cat.color);
      pin.style.setProperty('--poi-bg', cat.bg);
      pin.innerHTML = roleIconSvg(poi.category);

      const marker = L.marker(pos, {
        icon: L.divIcon({
          className: `indoor-node-marker${isDimmed ? ' is-dimmed-marker' : ''}`,
          html: pin,
          iconSize: [44, 44],
          iconAnchor: [22, 22],
        }),
        keyboard: !isDimmed,
        alt: `${poi.name || poi.node_id} (${floor.label})`,
        zIndexOffset:
          isHighlighted || isEndpoint || isTransfer
            ? 600
            : poi.category === 'lift' || poi.category === 'entrance'
              ? 220
              : 50,
      }).addTo(graphLayer);

      const pinAndShow = evt => {
        if (evt) L.DomEvent.stopPropagation(evt);
        highlightedPoiId = poi.node_id;
        renderFloorGraphAndRoute(floor);
        showIndoorHoverCard(poi, { pinned: true });
      };

      marker.on('mouseover', () => {
        if (!isDimmed) showIndoorHoverCard(poi, { pinned: false });
      });
      marker.on('mouseout', () => {
        if (pinnedPoiNode?.node_id !== poi.node_id) {
          hideIndoorHoverCard({ force: false });
        }
      });
      marker.on('click', pinAndShow);
      marker.on('add', () => {
        const el = marker.getElement();
        if (!el || isDimmed) return;
        el.setAttribute('aria-label', `${poi.name || poi.node_id}, ${cat.label}, ${floor.label}`);
        el.addEventListener('focus', () => showIndoorHoverCard(poi, { pinned: false }));
        el.addEventListener('blur', () => {
          if (pinnedPoiNode?.node_id !== poi.node_id) {
            hideIndoorHoverCard({ force: false });
          }
        });
        el.addEventListener('keydown', evt => {
          if (evt.key === 'Enter' || evt.key === ' ') {
            evt.preventDefault();
            pinAndShow(evt);
          }
        });
      });
    }
  }

  // Indoor graph nodes not already rendered by the POI directory (lifts, stairs, entrances, rooms)
  for (const node of floor.nodes || []) {
    if (renderedPoiNodeIds.has(node.node_id)) continue;
    const pos = pixelToSimpleLatLng(node.indoor_x, node.indoor_y, H);
    const isTransfer = transferNodeIds.has(node.node_id);
    const isEndpoint = node.node_id === startVal || node.node_id === destVal;
    const onRoute = routeNodeSet.has(node.node_id);

    const pin = document.createElement('div');
    pin.className = [
      'indoor-pin',
      `role-${node.role}`,
      isTransfer ? 'is-transfer' : '',
      isEndpoint ? 'is-endpoint' : '',
    ]
      .filter(Boolean)
      .join(' ');
    pin.innerHTML = roleIconSvg(node.role);
    const hoverTip = document.createElement('span');
    hoverTip.className = 'indoor-pin-label';
    hoverTip.textContent = node.name;
    pin.append(hoverTip);

    const marker = L.marker(pos, {
      icon: L.divIcon({
        className: 'indoor-node-marker',
        html: pin,
        iconSize: [44, 44],
        iconAnchor: [22, 22],
      }),
      title: node.name,
      alt: node.name,
      zIndexOffset: isTransfer || isEndpoint ? 400 : onRoute ? 200 : 0,
    }).addTo(graphLayer);

    const popup = document.createElement('div');
    const title = document.createElement('strong');
    title.textContent = node.name;
    const meta = document.createElement('p');
    const connects =
      node.connects_to_levels?.length > 0
        ? ` Connects to Aras ${node.connects_to_levels.join(', ')}.`
        : '';
    meta.textContent = `Block ${node.building_id} · ${floor.label} (${node.role}).${connects}`;
    popup.append(title, meta);

    if (node.selectable && endpointSelectCallback) {
      const actions = document.createElement('div');
      actions.className = 'indoor-popup-actions';
      const setStart = document.createElement('button');
      setStart.type = 'button';
      setStart.className = 'indoor-popup-btn';
      setStart.textContent = 'Set as start';
      setStart.addEventListener('click', () => {
        endpointSelectCallback('start', node.node_id);
        marker.closePopup();
      });
      const setDest = document.createElement('button');
      setDest.type = 'button';
      setDest.className = 'indoor-popup-btn';
      setDest.textContent = 'Set as destination';
      setDest.addEventListener('click', () => {
        endpointSelectCallback('destination', node.node_id);
        marker.closePopup();
      });
      actions.append(setStart, setDest);
      popup.append(actions);
    }
    marker.bindPopup(popup, {
      autoPanPaddingTopLeft: [24, 80],
      autoPanPaddingBottomRight: [116, 100],
    });
  }
}

function renderIndoorGuidance(bldg, floor) {
  const box = document.getElementById('indoor-guidance');
  if (!box) return;
  box.innerHTML = '';
  box.classList.remove('is-muted');

  const indoor = activeRoute?.indoor;
  const departureTr = (indoor?.floor_transitions || []).find(
    tr => tr.building_id === bldg.building_id && Number(tr.from_level) === Number(floor.level)
  );
  const exitTr = (indoor?.building_transitions || []).find(
    tr =>
      tr.type === 'exit_building' &&
      tr.building_id === bldg.building_id &&
      Number(tr.level) === Number(floor.level)
  );
  const switchBldgTr = (indoor?.building_transitions || []).find(
    tr =>
      tr.type === 'switch_building' &&
      tr.from_building_id === bldg.building_id
  );
  const floorSeg = (indoor?.segments || []).find(
    seg =>
      seg.mode === 'indoor' &&
      seg.building_id === bldg.building_id &&
      Number(seg.level) === Number(floor.level)
  );

  const body = document.createElement('div');
  body.className = 'indoor-guidance-body';

  if (departureTr) {
    box.hidden = false;
    const heading = document.createElement('strong');
    heading.textContent =
      departureTr.via === 'lift'
        ? `Floor change · Lift to ${departureTr.to_floor_label}`
        : departureTr.via === 'stairs'
          ? `Floor change · Stairs to ${departureTr.to_floor_label}`
          : `Floor change to ${departureTr.to_floor_label}`;
    const detail = document.createElement('span');
    detail.textContent = departureTr.instruction;
    body.append(heading, detail);
    box.append(body);

    const action = document.createElement('button');
    action.type = 'button';
    action.className = 'indoor-guidance-action';
    action.textContent = `Switch to ${departureTr.to_floor_label} →`;
    action.addEventListener('click', () => selectIndoorFloor(departureTr.to_level));
    box.append(action);
    return;
  }

  if (exitTr) {
    box.hidden = false;
    const heading = document.createElement('strong');
    heading.textContent = `Through-building route · ${floor.label}`;
    const detail = document.createElement('span');
    detail.textContent = exitTr.instruction;
    body.append(heading, detail);
    box.append(body);

    const action = document.createElement('button');
    action.type = 'button';
    action.className = 'indoor-guidance-action';
    action.textContent = 'Outdoor map →';
    action.addEventListener('click', () => closeIndoorView({ manual: true }));
    box.append(action);
    return;
  }

  if (switchBldgTr && floorSeg) {
    box.hidden = false;
    const heading = document.createElement('strong');
    heading.textContent = floorSeg.summary;
    const detail = document.createElement('span');
    detail.textContent = switchBldgTr.instruction;
    body.append(heading, detail);
    box.append(body);

    const action = document.createElement('button');
    action.type = 'button';
    action.className = 'indoor-guidance-action';
    action.textContent = `Open ${switchBldgTr.building_id} (${switchBldgTr.floor_label}) →`;
    action.addEventListener('click', () =>
      openIndoorBuilding(switchBldgTr.building_id, switchBldgTr.level)
    );
    box.append(action);
    return;
  }

  if (floorSeg) {
    box.hidden = false;
    const heading = document.createElement('strong');
    heading.textContent = floor.label;
    const detail = document.createElement('span');
    detail.textContent = floorSeg.summary;
    body.append(heading, detail);
    box.append(body);
    return;
  }

  // Idle floorplan browsing: hide bottom guidance bar to keep UI clean & uncluttered
  box.hidden = true;
}

function renderActiveIndoorState({ refit = false } = {}) {
  const bldg = catalogById.get(activeBuildingId);
  const floor = getActiveFloor();
  if (!bldg || !floor) return;

  const titleEl = document.getElementById('indoor-title');
  const subEl = document.getElementById('indoor-subtitle');
  const searchWrap = document.getElementById('indoor-search-wrap');
  const bldgPois = getBuildingPoiNodes(bldg.building_id);
  const floorPoisCount = bldgPois.filter(n => Number(n.level) === Number(floor.level)).length;

  if (titleEl) titleEl.textContent = `Block ${bldg.name} · ${floor.label}`;
  if (subEl) {
    subEl.textContent =
      bldgPois.length > 0
        ? `${floorPoisCount} rooms · Tap or hover a pin for details`
        : '2D indoor floorplan';
  }
  if (searchWrap) {
    searchWrap.hidden = bldgPois.length === 0;
  }
  if (bldgPois.length > 0) {
    renderPoiFilterStrip();
    renderPoiLegend();
  } else {
    renderPoiLegend();
  }

  renderFloorSwitcher();
  renderIndoorGuidance(bldg, floor);

  const mapInstance = ensureIndoorMap();
  if (!mapInstance) return;

  const bounds = [
    [0, 0],
    [floor.height, floor.width],
  ];
  if (imageOverlay) {
    mapInstance.removeLayer(imageOverlay);
  }
  imageOverlay = L.imageOverlay(floor.image_url, bounds).addTo(mapInstance);
  mapInstance.setMaxBounds([
    [-floor.height * 0.3, -floor.width * 0.3],
    [floor.height * 1.3, floor.width * 1.3],
  ]);

  renderFloorGraphAndRoute(floor);
  if (refit) {
    requestAnimationFrame(() => {
      mapInstance.invalidateSize();
      fitActiveFloorplan();
    });
  }
}

function syncViewModeState() {
  renderLauncherButtons();
}

export function openIndoorBuilding(buildingId, level) {
  const norm = String(buildingId || '').trim().toUpperCase();
  const bldg = catalogById.get(norm);
  if (!bldg) return false;

  const view = document.getElementById('indoor-view');
  if (!view) return false;

  const switchingBuilding = activeBuildingId !== norm || !isIndoorOpen;
  activeBuildingId = norm;
  const targetLevel = Number(level) || preferredEntryLevel(norm);
  activeLevel = bldg.floors.some(f => Number(f.level) === targetLevel)
    ? targetLevel
    : bldg.default_level;
  isIndoorOpen = true;
  view.hidden = false;
  syncViewModeState();

  if (switchingBuilding) {
    activePoiFilter = 'all';
    activePoiSearch = '';
    highlightedPoiId = null;
    hideIndoorHoverCard({ force: true });
    const searchInput = document.getElementById('indoor-search-input');
    if (searchInput) searchInput.value = '';
    const resultsEl = document.getElementById('indoor-search-results');
    if (resultsEl) resultsEl.hidden = true;
  }

  renderActiveIndoorState({ refit: switchingBuilding });
  return true;
}

export function selectIndoorFloor(level) {
  const bldg = catalogById.get(activeBuildingId);
  if (!bldg) return false;
  if (!bldg.floors.some(f => Number(f.level) === Number(level))) return false;
  const wasFocusedFromSearch = Boolean(highlightedPoiId);
  activeLevel = Number(level);
  highlightedPoiId = null;
  hideIndoorHoverCard({ force: true });
  renderActiveIndoorState({ refit: wasFocusedFromSearch });
  return true;
}

export function closeIndoorView({ manual = false } = {}) {
  const view = document.getElementById('indoor-view');
  if (view) view.hidden = true;
  hideIndoorHoverCard({ force: true });
  highlightedPoiId = null;
  if (manual && currentGeofenceBuilding) {
    manualDismissedBuilding = currentGeofenceBuilding;
  }
  isIndoorOpen = false;
  syncViewModeState();
}

export function hasIndoorBuilding(buildingId) {
  return catalogById.has(String(buildingId || '').trim().toUpperCase());
}

export function setActiveIndoorRoute(route) {
  activeRoute = route?.reachable ? route : null;
  renderLauncherButtons();
  if (isIndoorOpen) {
    renderActiveIndoorState({ refit: false });
  }
}

export function clearActiveIndoorRoute() {
  activeRoute = null;
  renderLauncherButtons();
  if (isIndoorOpen) {
    renderActiveIndoorState({ refit: false });
  }
}

function appendInteractivePoiShortcuts(route, container) {
  const routeNodeIds = new Set((route.node_ids || []).map(id => String(id).toUpperCase()));
  const matchedBuildings = [];
  for (const [bId, bldg] of catalogById.entries()) {
    const pois = getBuildingPoiNodes(bId);
    if (!pois.length) continue;
    const entIds = (bldg.entrance_node_ids || [bldg.entrance_node_id]).map(x =>
      String(x || '').toUpperCase()
    );
    const touchesBuilding =
      entIds.some(eid => routeNodeIds.has(eid)) ||
      routeNodeIds.has(bId) ||
      [...routeNodeIds].some(nid => nid.startsWith(`${bId}_`));
    if (touchesBuilding) {
      const targetLevel = routeNodeIds.has(`${bId}_L2`) ? 2 : bldg.default_level || 1;
      matchedBuildings.push({ bId, bldg, poiCount: pois.length, targetLevel });
    }
  }
  if (!matchedBuildings.length) return;

  const section = document.createElement('div');
  section.className = 'indoor-route-steps';
  const heading = document.createElement('h3');
  heading.textContent = 'Interactive building floorplan';
  section.append(heading);

  const list = document.createElement('ul');
  list.className = 'indoor-step-list';
  for (const { bId, bldg, poiCount, targetLevel } of matchedBuildings) {
    const li = document.createElement('li');
    li.className = 'indoor-step-item';
    const text = document.createElement('span');
    text.textContent = `Block ${bldg.name} · ${poiCount} rooms across Aras 1–5 (tap or hover pins for room details).`;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'indoor-step-open';
    btn.textContent = `Open ${bldg.name} →`;
    btn.addEventListener('click', () => openIndoorBuilding(bId, targetLevel));
    li.append(text, btn);
    list.append(li);
  }
  section.append(list);
  container.append(section);
}

export function renderRouteIndoorSteps(route, container) {
  if (!route?.reachable || !container) return;
  const indoor = route?.indoor;

  appendInteractivePoiShortcuts(route, container);

  if (!indoor?.has_indoor) return;

  const section = document.createElement('div');
  section.className = 'indoor-route-steps';
  const heading = document.createElement('h3');
  heading.textContent = '2D Indoor floor guidance';
  section.append(heading);

  const list = document.createElement('ul');
  list.className = 'indoor-step-list';

  // Combine segments and vertical transitions in travel order
  const transitionsByFromLevel = new Map();
  for (const tr of indoor.floor_transitions || []) {
    const key = `${tr.building_id}:${tr.from_level}`;
    if (!transitionsByFromLevel.has(key)) transitionsByFromLevel.set(key, []);
    transitionsByFromLevel.get(key).push(tr);
  }

  let addedRows = 0;
  for (const seg of indoor.segments || []) {
    if (seg.mode === 'indoor') {
      const li = document.createElement('li');
      li.className = 'indoor-step-item';
      const text = document.createElement('span');
      text.textContent = seg.summary;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'indoor-step-open';
      btn.textContent = `${seg.building_id} · ${seg.floor_label}`;
      btn.addEventListener('click', () => openIndoorBuilding(seg.building_id, seg.level));
      li.append(text, btn);
      list.append(li);
      addedRows++;

      const trKey = `${seg.building_id}:${seg.level}`;
      const trs = transitionsByFromLevel.get(trKey) || [];
      while (trs.length) {
        const tr = trs.shift();
        const trLi = document.createElement('li');
        trLi.className = 'indoor-step-item';
        const trText = document.createElement('span');
        trText.textContent = tr.instruction;
        const trBtn = document.createElement('button');
        trBtn.type = 'button';
        trBtn.className = 'indoor-step-open';
        trBtn.textContent = `Go to ${tr.to_floor_label}`;
        trBtn.addEventListener('click', () => openIndoorBuilding(tr.building_id, tr.to_level));
        trLi.append(trText, trBtn);
        list.append(trLi);
        addedRows++;
      }
    }
  }

  // Fallback when transitions exist on non-pixel level nodes (e.g. N28A_L2 -> N28A_ENT)
  for (const trs of transitionsByFromLevel.values()) {
    for (const tr of trs) {
      const trLi = document.createElement('li');
      trLi.className = 'indoor-step-item';
      const trText = document.createElement('span');
      trText.textContent = tr.instruction;
      const trBtn = document.createElement('button');
      trBtn.type = 'button';
      trBtn.className = 'indoor-step-open';
      trBtn.textContent = `${tr.building_id} · ${tr.to_floor_label}`;
      trBtn.addEventListener('click', () => openIndoorBuilding(tr.building_id, tr.to_level));
      trLi.append(trText, trBtn);
      list.append(trLi);
      addedRows++;
    }
  }

  if (addedRows > 0) {
    section.append(list);
    container.append(section);
  }
}

// Foreground GPS geofencing: auto-enter indoor mode inside N28/N28A, auto-exit when walking outdoors
export function notifyIndoorUserPosition(latitude, longitude, accuracy) {
  if (!catalogById.size || !Number.isFinite(latitude) || !Number.isFinite(longitude)) return;
  if (Number.isFinite(accuracy) && accuracy > MAX_GEOFENCE_ACCURACY_M) return;

  let detectedBuilding = null;
  let bestSignedDist = Infinity;
  for (const bldg of catalogById.values()) {
    const signedDist = signedPolygonDistanceMeters(latitude, longitude, bldg.geofence);
    if (signedDist <= ENTER_BUFFER_M && signedDist < bestSignedDist) {
      bestSignedDist = signedDist;
      detectedBuilding = bldg.building_id;
    }
  }

  // Hysteresis when already inside a building: keep current building until > EXIT_BUFFER_M outside
  if (!detectedBuilding && currentGeofenceBuilding) {
    const currentBldg = catalogById.get(currentGeofenceBuilding);
    if (currentBldg) {
      const distFromCurrent = signedPolygonDistanceMeters(
        latitude,
        longitude,
        currentBldg.geofence
      );
      if (distFromCurrent <= EXIT_BUFFER_M) {
        detectedBuilding = currentGeofenceBuilding;
      }
    }
  }

  const requiredFixes = accuracy <= 12 ? 1 : REQUIRED_CONSECUTIVE_FIXES;
  if (detectedBuilding !== currentGeofenceBuilding) {
    if (pendingCandidate === detectedBuilding) {
      pendingCount += 1;
    } else {
      pendingCandidate = detectedBuilding;
      pendingCount = 1;
    }
    if (pendingCount < requiredFixes) return;

    const previousBuilding = currentGeofenceBuilding;
    currentGeofenceBuilding = detectedBuilding;
    pendingCandidate = null;
    pendingCount = 0;

    if (detectedBuilding) {
      if (manualDismissedBuilding && manualDismissedBuilding !== detectedBuilding) {
        manualDismissedBuilding = null;
      }
      if (manualDismissedBuilding !== detectedBuilding) {
        openIndoorBuilding(detectedBuilding, preferredEntryLevel(detectedBuilding));
      }
    } else if (previousBuilding) {
      manualDismissedBuilding = null;
      if (isIndoorOpen) {
        closeIndoorView({ manual: false });
        showOutdoorBanner(
          `Exited Block ${previousBuilding} · Switched back to outdoor campus map.`
        );
      }
    }
  } else {
    pendingCandidate = null;
    pendingCount = 0;
  }
}

export function resetIndoorGeofence() {
  currentGeofenceBuilding = null;
  manualDismissedBuilding = null;
  pendingCandidate = null;
  pendingCount = 0;
}

export async function initIndoor({ onSelectEndpoint } = {}) {
  endpointSelectCallback = onSelectEndpoint || null;
  document.getElementById('indoor-back')?.addEventListener('click', () => {
    if (isIndoorOpen) closeIndoorView({ manual: true });
  });

  document.addEventListener('keydown', evt => {
    if (evt.key === 'Escape' && isIndoorOpen) {
      if (pinnedPoiNode) {
        highlightedPoiId = null;
        hideIndoorHoverCard({ force: true });
        const floor = getActiveFloor();
        if (floor && getBuildingPoiNodes(activeBuildingId).length > 0) {
          renderFloorGraphAndRoute(floor);
        }
        return;
      }
      closeIndoorView({ manual: true });
    }
  });

  const searchInput = document.getElementById('indoor-search-input');
  const searchClear = document.getElementById('indoor-search-clear');
  searchInput?.addEventListener('input', ev => {
    activePoiSearch = ev.target.value;
    renderIndoorSearchResults();
  });
  searchInput?.addEventListener('focus', () => {
    if (activePoiSearch.trim()) renderIndoorSearchResults();
  });
  searchClear?.addEventListener('click', () => {
    activePoiSearch = '';
    if (searchInput) {
      searchInput.value = '';
      searchInput.focus();
    }
    renderIndoorSearchResults();
  });

  document.addEventListener('iars:open-indoor', evt => {
    const { buildingId, level } = evt.detail || {};
    if (buildingId) {
      manualDismissedBuilding = null;
      openIndoorBuilding(buildingId, level);
    }
  });

  try {
    const data = await request('indoor/buildings');
    catalogById = new Map(
      (data.buildings || []).map(b => [String(b.building_id).toUpperCase(), b])
    );

    // Load surveyed interactive room POI directories (e.g. Block N28A's 154 rooms) in parallel
    await Promise.all(
      [...catalogById.keys()].map(async bId => {
        try {
          const poi = await request(`indoor/poi/${encodeURIComponent(bId)}`);
          if (poi && Array.isArray(poi.nodes) && poi.nodes.length > 0) {
            poiByBuildingId.set(bId, poi);
          }
        } catch {
          // Optional interactive POI directory; ignore if unavailable
        }
      })
    );

    renderLauncherButtons();
  } catch {
    // Graceful degradation: outdoor planner continues unaffected if indoor catalog fails.
    catalogById = new Map();
  }
}
