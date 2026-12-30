// Dedicated OpenStreetMap Outdoor Node & Edge Field Survey Editor (/survey)
// Produces Unified CSV v1.0 tables (buildings.csv, nodes.csv, edges.csv with waypoints_json)
// 100% compatible with `python scripts/init_database.py --csv-dir <dir>` and /indoor-survey.
// Pure graph/CSV helpers are exported so Node.js & pytest can verify end-to-end integrity.

export const STORAGE_KEY = 'utm_iars_osm_survey_v1';
const QUICKSTART_KEY = 'utm_iars_osm_quickstart_closed_v1';
const WHEELCHAIR_MIN_WIDTH_M = 0.815;
const WHEELCHAIR_MAX_SLOPE_DEG = 8.0;
const ADMISSIBILITY_TOLERANCE_M = 0.5;
const MAX_HISTORY = 40;

export const UTM_ZONES = {
  all: { label: 'All UTM', bounds: null },
  O1: { label: 'O1: N28 ↔ N28A', bounds: [[1.56372, 103.63702], [1.56515, 103.63848]] },
  O2: { label: 'O2: N28 ↔ N24', bounds: [[1.56280, 103.63765], [1.56435, 103.63945]] },
  O3: { label: 'O3: N24 ↔ Osman', bounds: [[1.56185, 103.63865], [1.56345, 103.64025]] },
  O4: { label: 'O4: UTM Digital', bounds: [[1.56225, 103.63835], [1.56335, 103.63945]] },
};

const ROLE_META = {
  junction: { label: 'Walkway Junction', prefix: 'OUT_J', nodeType: 'junction', defaultSelectable: false },
  entrance: { label: 'Building Entrance', prefix: 'OUT_ENT', nodeType: 'entrance', defaultSelectable: true },
  crossing: { label: 'Kerb / Crossing', prefix: 'OUT_X', nodeType: 'junction', defaultSelectable: false },
  ramp: { label: 'Ramp End', prefix: 'OUT_RAMP', nodeType: 'junction', defaultSelectable: false },
  stairs: { label: 'Stairs End', prefix: 'OUT_STAIRS', nodeType: 'junction', defaultSelectable: false },
  landmark: { label: 'Landmark Pin', prefix: 'OUT_LM', nodeType: 'building', defaultSelectable: true },
};

export const EDGE_PRESETS = {
  covered_walkway: {
    label: 'Covered Walkway',
    edge_type: 'walkway',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    surface: 'smooth_paved',
    kerb: 'none',
    covered: 'yes',
    slippery_when_wet: 'no',
    shared_with_vehicles: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  open_footpath: {
    label: 'Open Footpath',
    edge_type: 'walkway',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    surface: 'smooth_paved',
    kerb: 'none',
    covered: 'no',
    slippery_when_wet: 'no',
    shared_with_vehicles: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  outdoor_stairs: {
    label: 'Outdoor Stairs',
    edge_type: 'stairs',
    stairs: 'yes',
    stair_count: '',
    ramp: 'no',
    slope_deg: '0',
    surface: 'smooth_paved',
    kerb: 'none',
    covered: 'no',
    shared_with_vehicles: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  access_ramp: {
    label: 'Access Ramp',
    edge_type: 'ramp',
    stairs: 'no',
    stair_count: '',
    ramp: 'yes',
    surface: 'smooth_paved',
    kerb: 'cut',
    covered: 'partial',
    shared_with_vehicles: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  service_road: {
    label: 'Service Road',
    edge_type: 'road',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    surface: 'smooth_paved',
    kerb: 'none',
    covered: 'no',
    slippery_when_wet: 'no',
    shared_with_vehicles: 'yes',
    in_service: 'yes',
    is_blocked: 'no',
  },
  bridge: {
    label: 'Covered Bridge',
    edge_type: 'bridge',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    slope_deg: '0',
    surface: 'smooth_paved',
    kerb: 'none',
    covered: 'partial',
    shared_with_vehicles: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
};

export function haversineMeters(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = d => (d * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

export function roundCoord(v) {
  return Math.round(Number(v) * 1e6) / 1e6;
}

export function normalizeWaypoints(raw) {
  if (!raw) return [];
  let list = raw;
  if (typeof raw === 'string') {
    try {
      list = JSON.parse(raw);
    } catch {
      return [];
    }
  }
  if (!Array.isArray(list)) return [];
  const out = [];
  for (const pt of list) {
    if (Array.isArray(pt) && pt.length >= 2) {
      const lat = Number(pt[0]);
      const lon = Number(pt[1]);
      if (Number.isFinite(lat) && Number.isFinite(lon)) {
        out.push([roundCoord(lat), roundCoord(lon)]);
      }
    }
  }
  return out;
}

export function edgePolylinePoints(edge, nodeById) {
  const u = nodeById.get(edge.from_node);
  const v = nodeById.get(edge.to_node);
  if (!u || !v) return [];
  const pts = [[Number(u.lat), Number(u.lon)]];
  for (const wp of normalizeWaypoints(edge.waypoints)) {
    pts.push([wp[0], wp[1]]);
  }
  pts.push([Number(v.lat), Number(v.lon)]);
  return pts;
}

export function polylineLengthMeters(points) {
  if (!Array.isArray(points) || points.length < 2) return 0;
  let total = 0;
  for (let i = 0; i < points.length - 1; i++) {
    total += haversineMeters(points[i][0], points[i][1], points[i + 1][0], points[i + 1][1]);
  }
  return Math.round(total * 10) / 10;
}

export function computeEdgeAdmissibility(edge, nodeById) {
  const u = nodeById.get(edge.from_node);
  const v = nodeById.get(edge.to_node);
  if (!u || !v) {
    return { straightM: 0, polylineM: Number(edge.distance_m) || 0, shortfallM: 0, admissible: true };
  }
  const straightM = haversineMeters(Number(u.lat), Number(u.lon), Number(v.lat), Number(v.lon));
  const polylineM = polylineLengthMeters(edgePolylinePoints(edge, nodeById));
  const distM = Number(edge.distance_m) || 0;
  const shortfallM = straightM - distM;
  return {
    straightM: Math.round(straightM * 10) / 10,
    polylineM,
    shortfallM: Math.round(shortfallM * 100) / 100,
    admissible: distM > 0 && shortfallM <= ADMISSIBILITY_TOLERANCE_M,
  };
}

export function classifyEdgeRuleFlags(edge) {
  const flags = [];
  if (edge.is_blocked === 'yes') flags.push({ code: 'R5', label: 'Blocked', severity: 'hard' });
  if (edge.in_service === 'no') flags.push({ code: 'R6', label: 'Out of service', severity: 'hard' });
  if (
    edge.edge_type === 'stairs' ||
    edge.stairs === 'yes' ||
    (edge.stair_count !== '' && edge.stair_count != null && Number(edge.stair_count) > 0)
  ) {
    flags.push({ code: 'R1/R3', label: 'Stairs', severity: 'hard' });
  }
  if (edge.kerb === 'uncut') {
    flags.push({ code: 'R2/R4', label: 'Uncut kerb', severity: 'hard' });
  }
  if (edge.width_m !== '' && edge.width_m != null && Number(edge.width_m) < WHEELCHAIR_MIN_WIDTH_M) {
    flags.push({ code: 'R7', label: `Width < ${WHEELCHAIR_MIN_WIDTH_M}m`, severity: 'hard' });
  }
  if (edge.slope_deg !== '' && edge.slope_deg != null && Number(edge.slope_deg) > WHEELCHAIR_MAX_SLOPE_DEG) {
    flags.push({ code: 'R8', label: `Slope > ${WHEELCHAIR_MAX_SLOPE_DEG}°`, severity: 'hard' });
  }
  if (edge.verification_status === 'disputed') {
    flags.push({ code: 'QA', label: 'Disputed', severity: 'hard' });
  }
  if (edge.shared_with_vehicles === 'yes') {
    flags.push({ code: 'VEH', label: 'Shared road', severity: 'caution' });
  }
  if (edge.slippery_when_wet === 'yes') {
    flags.push({ code: 'WET', label: 'Slippery when wet', severity: 'caution' });
  }
  if (edge.open_hours) {
    flags.push({ code: 'R6', label: `Hours ${edge.open_hours}`, severity: 'caution' });
  }
  return flags;
}

export function isStepFreeWheelchairEdge(edge) {
  return !classifyEdgeRuleFlags(edge).some(f => f.severity === 'hard');
}

export function createPortalsOnlyState(today = new Date().toISOString().slice(0, 10)) {
  return {
    version: 1,
    session: {
      surveyor: 'S1',
      observed_date: today,
      verification_status: 'unverified',
    },
    buildings: {
      N28: {
        building_id: 'N28',
        name: 'Block N28 (Faculty of Computing)',
        description: 'Faculty of Computing lectures, labs and administration',
        entrance_node_ids: 'N28_ENT;N28_BRIDGE',
        step_free_entrance_ids: 'N28_ENT;N28_BRIDGE',
        lift_available: 'yes',
        lift_open: '07:30',
        lift_close: '22:00',
        lift_days: 'daily',
        ramp_locations: '',
        accessible_toilet: 'unknown',
        facilities: 'Surau;Lecture Halls;Labs',
        source: 'field_survey',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Verify lift hours and step-free entrances on site',
      },
      N28A: {
        building_id: 'N28A',
        name: 'Block N28A (Faculty of Computing)',
        description: 'Faculty of Computing laboratories and lecture rooms',
        entrance_node_ids: 'N28A_ENT;N28A_L2',
        step_free_entrance_ids: 'N28A_L2',
        lift_available: 'yes',
        lift_open: '07:30',
        lift_close: '22:00',
        lift_days: 'daily',
        ramp_locations: '',
        accessible_toilet: 'unknown',
        facilities: 'Labs;Lecture Rooms',
        source: 'field_survey',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Verify lift operational status and hours on site',
      },
      N24: {
        building_id: 'N24',
        name: 'Block N24',
        description: 'Academic lecture building near Faculty of Computing',
        entrance_node_ids: 'N24_ENT',
        step_free_entrance_ids: '',
        lift_available: 'unknown',
        lift_open: '',
        lift_close: '',
        lift_days: 'daily',
        ramp_locations: '',
        accessible_toilet: 'unknown',
        facilities: '',
        source: 'field_survey',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Verify main entrance, ramps and lift on site',
      },
      OSMAN: {
        building_id: 'OSMAN',
        name: 'Nasi Kandar Osman',
        description: 'Campus dining landmark near Block N24',
        entrance_node_ids: 'OSMAN_ENT',
        step_free_entrance_ids: '',
        lift_available: 'no',
        lift_open: '',
        lift_close: '',
        lift_days: 'daily',
        ramp_locations: '',
        accessible_toilet: 'unknown',
        facilities: 'Food Court',
        source: 'field_survey',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Verify entrance steps, kerbs and exact coordinates',
      },
      UTM_DIGITAL: {
        building_id: 'UTM_DIGITAL',
        name: 'UTM Digital (D07 CICT)',
        description: 'Centre for Information and Communication Technology',
        entrance_node_ids: 'UTM_DIGITAL_ENT',
        step_free_entrance_ids: '',
        lift_available: 'unknown',
        lift_open: '',
        lift_close: '',
        lift_days: 'daily',
        ramp_locations: '',
        accessible_toilet: 'unknown',
        facilities: 'IT Support;Labs',
        source: 'field_survey',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Verify main and ramp entrance coordinates on site',
      },
    },
    footprints: [],
    nodes: [
      {
        node_id: 'N28_ENT',
        name: 'Block N28 Main Entrance',
        node_type: 'entrance',
        role: 'entrance',
        selectable: true,
        is_portal: true,
        building_id: 'N28',
        level: 1,
        lat: 1.563941,
        lon: 103.638064,
        indoor_x: 1015.0,
        indoor_y: 355.0,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-17',
        verification_status: 'verified',
        notes: 'Shared outdoor/indoor Aras 1 main foyer entrance',
      },
      {
        node_id: 'N28_BRIDGE',
        name: 'N28 Connecting Bridge Portal',
        node_type: 'junction',
        role: 'entrance',
        selectable: true,
        is_portal: true,
        building_id: 'N28',
        level: 1,
        lat: 1.56433,
        lon: 103.637878,
        indoor_x: 480.0,
        indoor_y: 352.0,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-17',
        verification_status: 'unverified',
        notes: 'Shared outdoor/indoor N28 Aras 1 bridge portal toward N28A',
      },
      {
        node_id: 'N28A_ENT',
        name: 'Block N28A Main Entrance',
        node_type: 'entrance',
        role: 'entrance',
        selectable: true,
        is_portal: true,
        building_id: 'N28A',
        level: 1,
        lat: 1.564727,
        lon: 103.637297,
        indoor_x: 758.0,
        indoor_y: 362.0,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-17',
        verification_status: 'verified',
        notes: 'Shared outdoor/indoor Aras 1 main lobby entrance',
      },
      {
        node_id: 'N28A_L2',
        name: 'N28A Level 2 Bridge Landing',
        node_type: 'junction',
        role: 'entrance',
        selectable: true,
        is_portal: true,
        building_id: 'N28A',
        level: 2,
        lat: 1.564685,
        lon: 103.63747,
        indoor_x: 962.0,
        indoor_y: 252.0,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-17',
        verification_status: 'unverified',
        notes: 'Shared outdoor/indoor Aras 2 bridge landing from N28',
      },
      {
        node_id: 'N24_ENT',
        name: 'Block N24 Main Entrance',
        node_type: 'entrance',
        role: 'entrance',
        selectable: true,
        is_portal: false,
        building_id: 'N24',
        level: 0,
        lat: 1.562968,
        lon: 103.639172,
        indoor_x: null,
        indoor_y: null,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '',
        verification_status: 'unverified',
        notes: 'Estimated entrance pin; verify exact GPS on site',
      },
      {
        node_id: 'OSMAN_ENT',
        name: 'Nasi Kandar Osman Entrance',
        node_type: 'entrance',
        role: 'entrance',
        selectable: true,
        is_portal: false,
        building_id: 'OSMAN',
        level: 0,
        lat: 1.562668,
        lon: 103.639947,
        indoor_x: null,
        indoor_y: null,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '',
        verification_status: 'unverified',
        notes: 'Estimated entrance pin; verify steps and kerb on site',
      },
      {
        node_id: 'UTM_DIGITAL_ENT',
        name: 'UTM Digital (D07 CICT) Entrance',
        node_type: 'entrance',
        role: 'entrance',
        selectable: true,
        is_portal: false,
        building_id: 'UTM_DIGITAL',
        level: 0,
        lat: 1.562515,
        lon: 103.638907,
        indoor_x: null,
        indoor_y: null,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '',
        verification_status: 'unverified',
        notes: 'Estimated entrance pin; verify main and ramp entrances on site',
      },
      {
        node_id: 'PARK_N28',
        name: 'Parking Junction below N28',
        node_type: 'junction',
        role: 'junction',
        selectable: false,
        is_portal: false,
        building_id: '',
        level: 0,
        lat: 1.563955,
        lon: 103.63786,
        indoor_x: null,
        indoor_y: null,
        source: 'field_survey',
        osm_ref: '',
        observed_date: '2026-12-17',
        verification_status: 'unverified',
        notes: 'Outdoor parking junction between N28 stairs/road and N28A',
      },
    ],
    edges: [],
  };
}

export function nextSequentialId(prefix, existingSet, pad = 2) {
  let idx = 1;
  while (existingSet.has(`${prefix}${String(idx).padStart(pad, '0')}`)) idx++;
  return `${prefix}${String(idx).padStart(pad, '0')}`;
}

export function sanitizeNodeRecord(raw, today = '') {
  const nid = String(raw.node_id || '').trim();
  const nType = ['building', 'entrance', 'junction', 'level'].includes(raw.node_type)
    ? raw.node_type
    : 'junction';
  const rawName = String(raw.name || '').trim();
  const inferredSelectable =
    typeof raw.selectable === 'boolean'
      ? raw.selectable
      : nType !== 'junction' || (Boolean(rawName) && rawName !== nid);
  const role = raw.role || (nType === 'entrance' ? 'entrance' : nType === 'building' ? 'landmark' : 'junction');
  return {
    node_id: nid,
    name: rawName || nid,
    node_type: nType,
    role,
    selectable: inferredSelectable,
    is_portal: Boolean(raw.is_portal || (raw.indoor_x != null && raw.indoor_x !== '')),
    building_id: String(raw.building_id || '').trim(),
    level: Number.isFinite(Number(raw.level)) ? Number(raw.level) : 0,
    lat: roundCoord(raw.lat),
    lon: roundCoord(raw.lon),
    indoor_x: raw.indoor_x !== '' && raw.indoor_x != null ? Number(raw.indoor_x) : null,
    indoor_y: raw.indoor_y !== '' && raw.indoor_y != null ? Number(raw.indoor_y) : null,
    source: raw.source === 'osm' ? 'osm' : 'field_survey',
    osm_ref: String(raw.osm_ref || '').trim(),
    observed_date: String(raw.observed_date ?? today).trim(),
    verification_status: ['verified', 'unverified', 'disputed'].includes(raw.verification_status)
      ? raw.verification_status
      : 'unverified',
    notes: String(raw.notes || '').trim(),
  };
}

export function sanitizeEdgeRecord(raw, today = '') {
  const blankUnknown = val => {
    const s = val == null ? '' : String(val).trim();
    return s.toLowerCase() === 'unknown' ? '' : s;
  };
  const sharedRaw = String(raw.shared_with_vehicles ?? 'no').trim().toLowerCase();
  const inServiceRaw = String(raw.in_service ?? 'yes').trim().toLowerCase();
  const blockedRaw = String(raw.is_blocked ?? 'no').trim().toLowerCase();
  const eType = ['walkway', 'ramp', 'stairs', 'bridge', 'lift', 'corridor', 'road'].includes(
    raw.edge_type
  )
    ? raw.edge_type
    : 'walkway';
  return {
    edge_id: String(raw.edge_id || '').trim(),
    from_node: String(raw.from_node || '').trim(),
    to_node: String(raw.to_node || '').trim(),
    edge_type: eType,
    distance_m: Math.max(0.5, Math.round(Number(raw.distance_m || 1) * 10) / 10),
    stairs: blankUnknown(raw.stairs),
    stair_count: raw.stair_count === '' || raw.stair_count == null ? '' : String(raw.stair_count).trim(),
    ramp: blankUnknown(raw.ramp),
    slope_deg: raw.slope_deg === '' || raw.slope_deg == null ? '' : String(raw.slope_deg).trim(),
    width_m: raw.width_m === '' || raw.width_m == null ? '' : String(raw.width_m).trim(),
    surface: blankUnknown(raw.surface),
    kerb: blankUnknown(raw.kerb),
    covered: blankUnknown(raw.covered),
    slippery_when_wet: blankUnknown(raw.slippery_when_wet),
    obstacles: String(raw.obstacles || '').trim(),
    shared_with_vehicles: ['yes', 'true', '1'].includes(sharedRaw) ? 'yes' : 'no',
    open_hours: String(raw.open_hours || '').trim(),
    in_service: ['no', 'false', '0'].includes(inServiceRaw) ? 'no' : 'yes',
    is_blocked: ['yes', 'true', '1'].includes(blockedRaw) ? 'yes' : 'no',
    source: raw.source === 'osm' ? 'osm' : 'field_survey',
    osm_ref: String(raw.osm_ref || '').trim(),
    observed_date: String(raw.observed_date ?? today).trim(),
    verification_status: ['verified', 'unverified', 'disputed'].includes(raw.verification_status)
      ? raw.verification_status
      : 'unverified',
    surveyor: String(raw.surveyor || '').trim(),
    waypoints: normalizeWaypoints(raw.waypoints ?? raw.waypoints_json),
    notes: String(raw.notes || '').trim(),
  };
}

/**
 * Rename a node_id cleanly across state.nodes, all edges, and building entrance lists.
 */
export function renameNodeId(state, oldId, newId) {
  const cleanNew = String(newId || '').trim();
  if (!cleanNew || cleanNew === oldId) return { ok: false, reason: 'unchanged' };
  if (state.nodes.some(n => n.node_id === cleanNew)) {
    return { ok: false, reason: 'duplicate' };
  }
  const node = state.nodes.find(n => n.node_id === oldId);
  if (!node) return { ok: false, reason: 'missing' };

  const wasUnnamed = node.name === oldId;
  node.node_id = cleanNew;
  if (wasUnnamed) node.name = cleanNew;

  for (const e of state.edges) {
    if (e.from_node === oldId) e.from_node = cleanNew;
    if (e.to_node === oldId) e.to_node = cleanNew;
  }
  for (const b of Object.values(state.buildings || {})) {
    for (const key of ['entrance_node_ids', 'step_free_entrance_ids']) {
      if (!b[key]) continue;
      const parts = String(b[key])
        .split(';')
        .map(s => s.trim())
        .filter(Boolean)
        .map(id => (id === oldId ? cleanNew : id));
      b[key] = [...new Set(parts)].join(';');
    }
  }
  return { ok: true };
}

/**
 * Merge sourceNodeId into targetNodeId (e.g. snapping an OSM junction onto N28_ENT).
 */
export function mergeNodes(state, sourceNodeId, targetNodeId) {
  if (!sourceNodeId || !targetNodeId || sourceNodeId === targetNodeId) {
    return { ok: false, rewired: 0, dropped: 0 };
  }
  const srcIdx = state.nodes.findIndex(n => n.node_id === sourceNodeId);
  const dst = state.nodes.find(n => n.node_id === targetNodeId);
  if (srcIdx === -1 || !dst) return { ok: false, rewired: 0, dropped: 0 };
  const src = state.nodes[srcIdx];

  if (!dst.osm_ref && src.osm_ref) {
    dst.osm_ref = src.osm_ref;
  }

  let rewired = 0;
  let dropped = 0;
  const keptEdges = [];
  for (const e of state.edges) {
    let changed = false;
    if (e.from_node === sourceNodeId) {
      e.from_node = targetNodeId;
      changed = true;
    }
    if (e.to_node === sourceNodeId) {
      e.to_node = targetNodeId;
      changed = true;
    }
    if (e.from_node === e.to_node) {
      dropped++;
      continue;
    }
    if (changed) rewired++;
    keptEdges.push(e);
  }
  state.edges = keptEdges;
  state.nodes.splice(srcIdx, 1);

  const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));
  for (const e of state.edges) {
    if (e.from_node === targetNodeId || e.to_node === targetNodeId) {
      const adm = computeEdgeAdmissibility(e, nodeMap);
      if (!adm.admissible) {
        e.distance_m = Math.max(adm.polylineM, Math.ceil(adm.straightM * 10) / 10);
      }
    }
  }

  return { ok: true, rewired, dropped };
}

/**
 * Reverse an edge's direction (swaps from_node <-> to_node and reverses waypoints).
 */
export function reverseEdgeDirection(edge) {
  const prevFrom = edge.from_node;
  edge.from_node = edge.to_node;
  edge.to_node = prevFrom;
  edge.waypoints = normalizeWaypoints(edge.waypoints).reverse();
  return edge;
}

/**
 * Project a point (lat, lon) onto the nearest segment of a polyline and split it cleanly.
 */
function projectOntoPolyline(points, lat, lon) {
  const cosLat = Math.cos((lat * Math.PI) / 180) || 1;
  let best = { segIndex: 0, lat: points[0][0], lon: points[0][1], distSq: Infinity };

  for (let i = 0; i < points.length - 1; i++) {
    const [y1, x1] = points[i];
    const [y2, x2] = points[i + 1];
    const dx = (x2 - x1) * cosLat;
    const dy = y2 - y1;
    const lenSq = dx * dx + dy * dy;
    let t = lenSq > 0 ? (((lon - x1) * cosLat) * dx + (lat - y1) * dy) / lenSq : 0;
    t = Math.max(0.05, Math.min(0.95, t));
    const projLat = y1 + t * (y2 - y1);
    const projLon = x1 + t * (x2 - x1);
    const dSq = (projLat - lat) ** 2 + ((projLon - lon) * cosLat) ** 2;
    if (dSq < best.distSq) {
      best = { segIndex: i, lat: roundCoord(projLat), lon: roundCoord(projLon), distSq: dSq };
    }
  }
  return best;
}

/**
 * Split an existing edge at (lat, lon), creating a new OUT_Jxx junction node and two edges
 * while accurately dividing intermediate waypoints and recalculating both segment distances.
 */
export function splitEdgeAtPoint(state, edgeId, lat, lon) {
  const eIdx = state.edges.findIndex(e => e.edge_id === edgeId);
  if (eIdx === -1) return null;
  const edge = state.edges[eIdx];
  const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));
  const pts = edgePolylinePoints(edge, nodeMap);
  if (pts.length < 2) return null;

  const proj = projectOntoPolyline(pts, Number(lat), Number(lon));
  const splitPt = [proj.lat, proj.lon];

  const existingNodes = new Set(state.nodes.map(n => n.node_id));
  const newNodeId = nextSequentialId('OUT_J', existingNodes, 2);
  const newNode = sanitizeNodeRecord(
    {
      node_id: newNodeId,
      name: newNodeId,
      node_type: 'junction',
      role: 'junction',
      selectable: false,
      building_id: '',
      level: 0,
      lat: splitPt[0],
      lon: splitPt[1],
      source: 'field_survey',
      osm_ref: '',
      observed_date: state.session?.observed_date || '',
      verification_status: state.session?.verification_status || 'unverified',
      notes: `Split from ${edge.edge_id}`,
    },
    state.session?.observed_date || ''
  );

  const wps = normalizeWaypoints(edge.waypoints);
  const wpFirst = wps.slice(0, proj.segIndex);
  const wpSecond = wps.slice(proj.segIndex);

  const polyA = [pts[0], ...wpFirst, splitPt];
  const polyB = [splitPt, ...wpSecond, pts[pts.length - 1]];
  const lenA = Math.max(0.5, polylineLengthMeters(polyA));
  const lenB = Math.max(0.5, polylineLengthMeters(polyB));

  const existingEdges = new Set(state.edges.map(e => e.edge_id));
  existingEdges.delete(edge.edge_id);
  const idA = existingEdges.has(`${edge.edge_id}_A`)
    ? nextSequentialId('OUT_E', existingEdges, 2)
    : `${edge.edge_id}_A`;
  existingEdges.add(idA);
  const idB = existingEdges.has(`${edge.edge_id}_B`)
    ? nextSequentialId('OUT_E', existingEdges, 2)
    : `${edge.edge_id}_B`;

  const edgeA = sanitizeEdgeRecord({
    ...edge,
    edge_id: idA,
    from_node: edge.from_node,
    to_node: newNodeId,
    distance_m: lenA,
    waypoints: wpFirst,
  });
  const edgeB = sanitizeEdgeRecord({
    ...edge,
    edge_id: idB,
    from_node: newNodeId,
    to_node: edge.to_node,
    distance_m: lenB,
    waypoints: wpSecond,
  });

  state.nodes.push(newNode);
  state.edges.splice(eIdx, 1, edgeA, edgeB);
  return { node: newNode, edges: [edgeA, edgeB] };
}

/**
 * Merge another graph payload (live OSM fetch, DB graph, or teammate JSON draft) into state.
 * When `preferVerified` is true (e.g. merging a teammate's WhatsApp JSON), verified records
 * from the incoming file safely upgrade local unverified OSM placeholders.
 */
export function mergeGraphPayload(
  state,
  payload,
  { preserveExisting = true, preferVerified = false } = {}
) {
  const today = state.session?.observed_date || new Date().toISOString().slice(0, 10);
  const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
  const edgeById = new Map(state.edges.map(e => [e.edge_id, e]));
  let addedNodes = 0;
  let updatedNodes = 0;
  let addedEdges = 0;
  let updatedEdges = 0;

  const shouldUpgrade = (existing, incoming) => {
    if (!preserveExisting) return true;
    if (!preferVerified) return false;
    return existing.verification_status !== 'verified' && incoming.verification_status === 'verified';
  };

  for (const rawN of payload.nodes || []) {
    const cleanN = sanitizeNodeRecord(rawN, today);
    if (!cleanN.node_id) continue;
    const existing = nodeById.get(cleanN.node_id);
    if (!existing) {
      state.nodes.push(cleanN);
      nodeById.set(cleanN.node_id, cleanN);
      addedNodes++;
    } else if (shouldUpgrade(existing, cleanN)) {
      Object.assign(existing, cleanN);
      updatedNodes++;
    }
  }

  for (const rawE of payload.edges || []) {
    const cleanE = sanitizeEdgeRecord(rawE, today);
    if (!cleanE.edge_id || !cleanE.from_node || !cleanE.to_node) continue;
    if (!nodeById.has(cleanE.from_node) || !nodeById.has(cleanE.to_node)) continue;
    const existing = edgeById.get(cleanE.edge_id);
    if (!existing) {
      state.edges.push(cleanE);
      edgeById.set(cleanE.edge_id, cleanE);
      addedEdges++;
    } else if (shouldUpgrade(existing, cleanE)) {
      Object.assign(existing, cleanE);
      updatedEdges++;
    }
  }

  if (payload.buildings && typeof payload.buildings === 'object') {
    state.buildings = state.buildings || {};
    for (const [bId, bVal] of Object.entries(payload.buildings)) {
      if (!state.buildings[bId] || !preserveExisting) {
        state.buildings[bId] = { ...(state.buildings[bId] || {}), ...bVal, building_id: bId };
      }
    }
  }

  if (Array.isArray(payload.footprints) && payload.footprints.length) {
    state.footprints = state.footprints || [];
    const seenFp = new Set(state.footprints.map(f => f.osm_ref || f.building_id));
    for (const fp of payload.footprints) {
      const key = fp.osm_ref || fp.building_id;
      if (!seenFp.has(key)) {
        state.footprints.push(fp);
        seenFp.add(key);
      }
    }
  }

  return { addedNodes, updatedNodes, addedEdges, updatedEdges };
}

/**
 * Audit outdoor OSM graph: A* admissibility, Core-5 attribute completeness,
 * verification progress, isolated nodes, and wheelchair connectivity across landmarks.
 */
export function auditOutdoorGraph(state) {
  const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
  const adjAll = new Map();
  const adjWc = new Map();
  for (const n of state.nodes) {
    adjAll.set(n.node_id, []);
    adjWc.set(n.node_id, []);
  }

  const warnings = [];
  let admissibilityErrors = 0;
  let verifiedEdges = 0;
  let coreFilledSlots = 0;
  const totalCoreSlots = state.edges.length * 5;
  let barrierEdgeCount = 0;

  for (const e of state.edges) {
    const u = nodeById.get(e.from_node);
    const v = nodeById.get(e.to_node);
    if (!u || !v) {
      warnings.push(`Edge ${e.edge_id}: references missing endpoint node.`);
      continue;
    }

    if (e.verification_status === 'verified') verifiedEdges++;
    if (e.stairs !== '') coreFilledSlots++;
    if (e.ramp !== '') coreFilledSlots++;
    if (e.slope_deg !== '') coreFilledSlots++;
    if (e.width_m !== '') coreFilledSlots++;
    if (e.covered !== '') coreFilledSlots++;

    if (e.is_blocked !== 'yes' && e.in_service !== 'no') {
      adjAll.get(u.node_id)?.push(v.node_id);
      adjAll.get(v.node_id)?.push(u.node_id);
    }
    if (isStepFreeWheelchairEdge(e)) {
      adjWc.get(u.node_id)?.push(v.node_id);
      adjWc.get(v.node_id)?.push(u.node_id);
    } else {
      barrierEdgeCount++;
    }

    const adm = computeEdgeAdmissibility(e, nodeById);
    if (!adm.admissible) {
      admissibilityErrors++;
      warnings.push(
        `Edge ${e.edge_id}: distance ${e.distance_m}m is shorter than straight-line ${adm.straightM}m (fails A* admissibility).`
      );
    }
  }

  function bfs(adj, seed) {
    const seen = new Set([seed]);
    const queue = [seed];
    while (queue.length) {
      const cur = queue.shift();
      for (const nxt of adj.get(cur) || []) {
        if (!seen.has(nxt)) {
          seen.add(nxt);
          queue.push(nxt);
        }
      }
    }
    return seen;
  }

  const entrances = state.nodes.filter(n => n.node_type === 'entrance' || n.role === 'entrance');
  let connectedEntrances = 0;
  let wcConnectedEntrances = 0;
  if (entrances.length > 0) {
    const anchor = entrances.find(n => n.node_id === 'N28_ENT') || entrances[0];
    const reached = bfs(adjAll, anchor.node_id);
    const reachedWc = bfs(adjWc, anchor.node_id);
    connectedEntrances = entrances.filter(e => reached.has(e.node_id)).length;
    wcConnectedEntrances = entrances.filter(e => reachedWc.has(e.node_id)).length;
    const unlinked = entrances.filter(e => !reached.has(e.node_id));
    if (unlinked.length > 0) {
      warnings.push(
        `${unlinked.length} entrance(s) not yet connected to ${anchor.node_id}: ${unlinked
          .slice(0, 4)
          .map(n => n.node_id)
          .join(', ')}.`
      );
    }
  }

  const degree = new Map(state.nodes.map(n => [n.node_id, 0]));
  for (const e of state.edges) {
    if (degree.has(e.from_node)) degree.set(e.from_node, degree.get(e.from_node) + 1);
    if (degree.has(e.to_node)) degree.set(e.to_node, degree.get(e.to_node) + 1);
  }
  const isolatedCount = [...degree.values()].filter(d => d === 0).length;
  if (isolatedCount > 0) {
    warnings.push(`${isolatedCount} node(s) have 0 connected edges.`);
  }

  const verifiedPct = state.edges.length
    ? Math.round((verifiedEdges / state.edges.length) * 100)
    : 0;
  const completenessPct = totalCoreSlots ? Math.round((coreFilledSlots / totalCoreSlots) * 100) : 0;

  let ok = admissibilityErrors === 0 && isolatedCount === 0;
  let badgeText = '';
  if (admissibilityErrors > 0) {
    ok = false;
    badgeText = `${admissibilityErrors} A* distance error(s)`;
  } else if (entrances.length > 1 && connectedEntrances < entrances.length) {
    ok = false;
    badgeText = `${connectedEntrances}/${entrances.length} entrances connected`;
  } else if (entrances.length > 1) {
    badgeText = `All ${entrances.length} entrances linked · ${wcConnectedEntrances}/${entrances.length} step-free`;
  } else {
    badgeText = `${state.nodes.length} nodes · ${state.edges.length} edges ready`;
  }

  return {
    ok,
    badgeText,
    warnings,
    verifiedPct,
    completenessPct,
    admissibilityErrors,
    isolatedCount,
    barrierEdgeCount,
    connectedEntrances,
    wcConnectedEntrances,
    totalEntrances: entrances.length,
  };
}

const SURFACE_TO_SCORE = {
  smooth_paved: '1',
  tiles: '3',
  rough_paved: '6',
  gravel: '9',
  grass: '9',
  dirt: '9',
};

function csvEscape(val) {
  const s = val == null ? '' : String(val);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/**
 * RFC-4180 CSV parser supporting quoted commas (critical for waypoints_json!) and escaped quotes.
 */
export function parseCsvText(text) {
  const rows = [];
  let row = [];
  let field = '';
  let inQuotes = false;
  const clean = String(text || '').replace(/^\uFEFF/, '');

  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (inQuotes) {
      if (ch === '"') {
        if (clean[i + 1] === '"') {
          field += '"';
          i++;
        } else {
          inQuotes = false;
        }
      } else {
        field += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      row.push(field);
      field = '';
    } else if (ch === '\r') {
      continue;
    } else if (ch === '\n') {
      row.push(field);
      if (row.some(c => c.trim() !== '')) rows.push(row);
      row = [];
      field = '';
    } else {
      field += ch;
    }
  }
  row.push(field);
  if (row.some(c => c.trim() !== '')) rows.push(row);
  if (rows.length < 2) return [];

  const headers = rows[0].map(h => h.trim());
  return rows.slice(1).map(cells => {
    const obj = {};
    headers.forEach((h, idx) => {
      obj[h] = cells[idx] ?? '';
    });
    return obj;
  });
}

/**
 * Import parsed CSV text files ({ nodesCsv?, edgesCsv?, buildingsCsv? }) into state.
 */
export function importCsvFilesIntoState(state, { nodesCsv = '', edgesCsv = '', buildingsCsv = '' }) {
  const payload = { nodes: [], edges: [], buildings: {} };
  if (buildingsCsv) {
    for (const r of parseCsvText(buildingsCsv)) {
      const bId = String(r.building_id || '').trim();
      if (!bId) continue;
      payload.buildings[bId] = {
        building_id: bId,
        name: r.name || bId,
        description: r.description || '',
        entrance_node_ids: r.entrance_node_ids || '',
        step_free_entrance_ids: r.step_free_entrance_ids || '',
        lift_available: r.lift_available || 'unknown',
        lift_open: r.lift_open || '',
        lift_close: r.lift_close || '',
        lift_days: r.lift_days || 'daily',
        ramp_locations: r.ramp_locations || '',
        accessible_toilet: r.accessible_toilet || 'unknown',
        facilities: r.facilities || '',
        source: r.source || 'field_survey',
        observed_date: r.observed_date || '',
        verification_status: r.verification_status || 'unverified',
        notes: r.notes || '',
      };
    }
  }
  if (nodesCsv) {
    for (const r of parseCsvText(nodesCsv)) {
      if (!r.node_id || r.lat === '' || r.lon === '') continue;
      payload.nodes.push(r);
    }
  }
  if (edgesCsv) {
    for (const r of parseCsvText(edgesCsv)) {
      if (!r.edge_id || !r.from_node || !r.to_node) continue;
      payload.edges.push({
        ...r,
        waypoints: normalizeWaypoints(r.waypoints_json || r.waypoints),
      });
    }
  }
  return mergeGraphPayload(state, payload, { preserveExisting: false });
}

/**
 * Export Unified CSV Contract v1.0 tables (14-col nodes, 26-col edges, 16-col buildings)
 * directly compatible with `python scripts/init_database.py --csv-dir <dir>`.
 */
export function buildUnifiedCsvBundle(state) {
  const today = state.session?.observed_date || new Date().toISOString().slice(0, 10);

  const nodeHeaders = [
    'node_id',
    'name',
    'node_type',
    'building_id',
    'level',
    'lat',
    'lon',
    'indoor_x',
    'indoor_y',
    'source',
    'osm_ref',
    'observed_date',
    'verification_status',
    'notes',
  ];
  const nodeRows = [nodeHeaders.join(',')];
  for (const n of state.nodes) {
    const nType = ['building', 'entrance', 'junction', 'level'].includes(n.node_type)
      ? n.node_type
      : 'junction';
    const exportName =
      nType === 'junction' && !n.selectable ? n.node_id : (n.name || n.node_id).trim();
    let notes = String(n.notes || '').trim();
    if (nType === 'junction' && !n.selectable && n.name && n.name !== n.node_id && !notes.includes(n.name)) {
      notes = notes ? `${n.name}; ${notes}` : n.name;
    }
    const row = {
      node_id: n.node_id,
      name: exportName,
      node_type: nType,
      building_id: n.building_id || '',
      level: Number(n.level || 0),
      lat: roundCoord(n.lat),
      lon: roundCoord(n.lon),
      indoor_x: n.indoor_x != null && n.indoor_x !== '' ? Math.round(Number(n.indoor_x) * 10) / 10 : '',
      indoor_y: n.indoor_y != null && n.indoor_y !== '' ? Math.round(Number(n.indoor_y) * 10) / 10 : '',
      source: n.source || 'field_survey',
      osm_ref: n.osm_ref || '',
      observed_date: n.observed_date || today,
      verification_status: n.verification_status || 'unverified',
      notes,
    };
    nodeRows.push(nodeHeaders.map(h => csvEscape(row[h])).join(','));
  }

  const edgeHeaders = [
    'edge_id',
    'from_node',
    'to_node',
    'edge_type',
    'distance_m',
    'stairs',
    'stair_count',
    'ramp',
    'slope_deg',
    'width_m',
    'surface',
    'surface_score',
    'kerb',
    'covered',
    'slippery_when_wet',
    'obstacles',
    'shared_with_vehicles',
    'open_hours',
    'in_service',
    'is_blocked',
    'waypoints_json',
    'source',
    'osm_ref',
    'observed_date',
    'verification_status',
    'surveyor',
    'notes',
  ];
  const edgeRows = [edgeHeaders.join(',')];
  const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));
  for (const e of state.edges) {
    const u = nodeMap.get(e.from_node);
    const v = nodeMap.get(e.to_node);
    const minStraight =
      u && v ? haversineMeters(Number(u.lat), Number(u.lon), Number(v.lat), Number(v.lon)) : 0.5;
    const safeDist = Math.max(Number(e.distance_m) || 1.0, Math.ceil(minStraight * 100) / 100);
    const wps = normalizeWaypoints(e.waypoints);
    const row = {
      edge_id: e.edge_id,
      from_node: e.from_node,
      to_node: e.to_node,
      edge_type: e.edge_type || 'walkway',
      distance_m: safeDist,
      stairs: e.stairs || '',
      stair_count: e.stair_count ?? '',
      ramp: e.ramp || '',
      slope_deg: e.slope_deg ?? '',
      width_m: e.width_m ?? '',
      surface: e.surface || '',
      surface_score: SURFACE_TO_SCORE[e.surface] || '',
      kerb: e.kerb || '',
      covered: e.covered || '',
      slippery_when_wet: e.slippery_when_wet || '',
      obstacles: e.obstacles || '',
      shared_with_vehicles: e.shared_with_vehicles || 'no',
      open_hours: e.open_hours || '',
      in_service: e.in_service || 'yes',
      is_blocked: e.is_blocked || 'no',
      waypoints_json: wps.length ? JSON.stringify(wps) : '',
      source: e.source || 'field_survey',
      osm_ref: e.osm_ref || '',
      observed_date: e.observed_date || today,
      verification_status: e.verification_status || 'unverified',
      surveyor: e.surveyor || state.session?.surveyor || '',
      notes: e.notes || '',
    };
    edgeRows.push(edgeHeaders.map(h => csvEscape(row[h])).join(','));
  }

  const bldgHeaders = [
    'building_id',
    'name',
    'description',
    'entrance_node_ids',
    'step_free_entrance_ids',
    'lift_available',
    'lift_open',
    'lift_close',
    'lift_days',
    'ramp_locations',
    'accessible_toilet',
    'facilities',
    'source',
    'observed_date',
    'verification_status',
    'notes',
  ];
  const bldgRows = [bldgHeaders.join(',')];
  for (const bId of Object.keys(state.buildings || {})) {
    const b = state.buildings[bId];
    const autoEntrances = state.nodes
      .filter(
        n =>
          n.building_id === bId &&
          (n.node_type === 'entrance' || n.role === 'entrance' || n.is_portal)
      )
      .map(n => n.node_id);
    const row = {
      building_id: bId,
      name: b.name || bId,
      description: b.description || '',
      entrance_node_ids: b.entrance_node_ids || autoEntrances.join(';'),
      step_free_entrance_ids: b.step_free_entrance_ids || '',
      lift_available: b.lift_available || 'unknown',
      lift_open: b.lift_open || '',
      lift_close: b.lift_close || '',
      lift_days: b.lift_days || 'daily',
      ramp_locations: b.ramp_locations || '',
      accessible_toilet: b.accessible_toilet || 'unknown',
      facilities: b.facilities || '',
      source: b.source || 'field_survey',
      observed_date: b.observed_date || today,
      verification_status: b.verification_status || state.session?.verification_status || 'unverified',
      notes: b.notes || '',
    };
    bldgRows.push(bldgHeaders.map(h => csvEscape(row[h])).join(','));
  }

  return {
    nodesCsv: nodeRows.join('\n') + '\n',
    edgesCsv: edgeRows.join('\n') + '\n',
    buildingsCsv: bldgRows.join('\n') + '\n',
  };
}

/**
 * Export edited nodes & curved edges as standard RFC-7946 GeoJSON FeatureCollection ([lon, lat]).
 */
export function buildGeoJsonFeatureCollection(state) {
  const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
  const features = [];

  for (const n of state.nodes) {
    features.push({
      type: 'Feature',
      id: n.node_id,
      geometry: { type: 'Point', coordinates: [roundCoord(n.lon), roundCoord(n.lat)] },
      properties: {
        feature_kind: 'node',
        node_id: n.node_id,
        name: n.name,
        node_type: n.node_type,
        building_id: n.building_id || null,
        level: n.level,
        source: n.source,
        osm_ref: n.osm_ref || null,
        verification_status: n.verification_status,
        observed_date: n.observed_date || null,
        notes: n.notes || '',
      },
    });
  }

  for (const e of state.edges) {
    const pts = edgePolylinePoints(e, nodeById);
    if (pts.length < 2) continue;
    features.push({
      type: 'Feature',
      id: e.edge_id,
      geometry: {
        type: 'LineString',
        coordinates: pts.map(([lat, lon]) => [roundCoord(lon), roundCoord(lat)]),
      },
      properties: {
        feature_kind: 'edge',
        edge_id: e.edge_id,
        from_node: e.from_node,
        to_node: e.to_node,
        edge_type: e.edge_type,
        distance_m: e.distance_m,
        stairs: e.stairs || 'unknown',
        stair_count: e.stair_count === '' ? null : Number(e.stair_count),
        ramp: e.ramp || 'unknown',
        slope_deg: e.slope_deg === '' ? null : Number(e.slope_deg),
        width_m: e.width_m === '' ? null : Number(e.width_m),
        surface: e.surface || 'unknown',
        kerb: e.kerb || 'unknown',
        covered: e.covered || 'unknown',
        slippery_when_wet: e.slippery_when_wet || 'unknown',
        shared_with_vehicles: e.shared_with_vehicles === 'yes',
        in_service: e.in_service !== 'no',
        is_blocked: e.is_blocked === 'yes',
        source: e.source,
        osm_ref: e.osm_ref || null,
        verification_status: e.verification_status,
        surveyor: e.surveyor || null,
        notes: e.notes || '',
      },
    });
  }

  return { type: 'FeatureCollection', features };
}

/**
 * Find the nearest unverified edge to a reference coordinate so surveyors can walk
 * smoothly from one segment to the next using "Verify & Next".
 */
export function findNearestUnverifiedEdge(state, refLat = 1.563941, refLon = 103.638064, excludeEdgeId = null) {
  const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
  let best = null;
  let bestDist = Infinity;

  for (const e of state.edges) {
    if (e.edge_id === excludeEdgeId) continue;
    if (e.verification_status === 'verified') continue;
    const pts = edgePolylinePoints(e, nodeById);
    if (pts.length < 2) continue;
    const mid = pts[Math.floor(pts.length / 2)];
    const d = haversineMeters(Number(refLat), Number(refLon), mid[0], mid[1]);
    if (d < bestDist) {
      bestDist = d;
      best = e;
    }
  }
  return best;
}

/**
 * Plain-English progress update ready to paste into the team WhatsApp group chat.
 */
export function buildWhatsAppProgressSummary(state) {
  const audit = auditOutdoorGraph(state);
  const verifiedCount = state.edges.filter(e => e.verification_status === 'verified').length;
  const who = state.session?.surveyor || 'S1';
  const when = state.session?.observed_date || new Date().toISOString().slice(0, 10);
  return (
    `UTM Field Survey Update (${who} · ${when}): ` +
    `${verifiedCount}/${state.edges.length} paths verified (${audit.verifiedPct}%), ` +
    `${state.nodes.length} points, core fields ${audit.completenessPct}% filled, ` +
    `${audit.admissibilityErrors} distance issue(s). Attached my JSON team file.`
  );
}

/**
 * Browser-side OSM Overpass JSON converter (used when running as standalone portable HTML
 * without a local Flask server).
 */
export function convertOverpassJsonInBrowser(data, today = new Date().toISOString().slice(0, 10), includeRoads = true) {
  const els = data?.elements || [];
  const pedSet = new Set(['footway', 'path', 'pedestrian', 'steps', 'corridor', 'cycleway', 'living_street', 'track']);
  const roadSet = new Set(['service', 'residential', 'unclassified', 'tertiary', 'tertiary_link']);
  const surfMap = {
    asphalt: 'smooth_paved', concrete: 'smooth_paved', paved: 'smooth_paved',
    paving_stones: 'tiles', tiles: 'tiles', sett: 'rough_paved', cobblestone: 'rough_paved',
    unpaved: 'gravel', gravel: 'gravel', grass: 'grass', dirt: 'dirt', ground: 'dirt',
  };
  const osmNodes = new Map();
  for (const e of els) {
    if (e.type === 'node' && e.lat != null && e.lon != null) osmNodes.set(e.id, e);
  }
  const ways = els.filter(
    e =>
      e.type === 'way' &&
      Array.isArray(e.nodes) &&
      e.nodes.length >= 2 &&
      (pedSet.has(e.tags?.highway) || (includeRoads && roadSet.has(e.tags?.highway)))
  );
  const useCount = new Map();
  for (const w of ways) {
    for (const id of new Set(w.nodes)) useCount.set(id, (useCount.get(id) || 0) + 1);
  }
  const keep = new Set();
  for (const w of ways) {
    keep.add(w.nodes[0]);
    keep.add(w.nodes[w.nodes.length - 1]);
  }
  for (const [id, c] of useCount.entries()) {
    if (c >= 2 || osmNodes.get(id)?.tags?.entrance) keep.add(id);
  }
  const nodes = [];
  for (const id of [...keep].sort((a, b) => a - b)) {
    const n = osmNodes.get(id);
    if (!n) continue;
    const isEnt = Boolean(n.tags?.entrance);
    nodes.push({
      node_id: `OSM${id}`,
      name: n.tags?.name || `OSM${id}`,
      node_type: isEnt ? 'entrance' : 'junction',
      role: isEnt ? 'entrance' : 'junction',
      selectable: isEnt || Boolean(n.tags?.name),
      building_id: '',
      level: 0,
      lat: roundCoord(n.lat),
      lon: roundCoord(n.lon),
      source: 'osm',
      osm_ref: `node/${id}`,
      observed_date: today,
      verification_status: 'unverified',
      notes: isEnt ? `OSM entrance=${n.tags.entrance}` : '',
    });
  }
  const edges = [];
  for (const w of ways) {
    const tags = w.tags || {};
    const hw = tags.highway || 'footway';
    const cuts = w.nodes.map((r, i) => (keep.has(r) ? i : -1)).filter(i => i >= 0);
    let segIdx = 0;
    for (let k = 0; k < cuts.length - 1; k++) {
      const slice = w.nodes.slice(cuts[k], cuts[k + 1] + 1).map(r => osmNodes.get(r)).filter(Boolean);
      if (slice.length < 2) continue;
      const fromRef = w.nodes[cuts[k]];
      const toRef = w.nodes[cuts[k + 1]];
      if (fromRef === toRef) continue;
      segIdx++;
      const pts = slice.map(p => [roundCoord(p.lat), roundCoord(p.lon)]);
      const dist = Math.max(0.5, polylineLengthMeters(pts));
      edges.push({
        edge_id: `OSM_W${w.id}_${segIdx}`,
        from_node: `OSM${fromRef}`,
        to_node: `OSM${toRef}`,
        edge_type: hw === 'steps' ? 'stairs' : tags.bridge === 'yes' ? 'bridge' : roadSet.has(hw) ? 'road' : 'walkway',
        distance_m: dist,
        stairs: hw === 'steps' ? 'yes' : '',
        stair_count: /^\d+$/.test(tags.step_count || '') ? tags.step_count : '',
        ramp: tags.ramp === 'yes' ? 'yes' : '',
        slope_deg: '',
        width_m: '',
        surface: surfMap[(tags.surface || '').toLowerCase()] || '',
        kerb: '',
        covered: tags.covered === 'yes' || tags.indoor === 'yes' ? 'yes' : '',
        slippery_when_wet: '',
        obstacles: '',
        shared_with_vehicles: roadSet.has(hw) ? 'yes' : 'no',
        open_hours: '',
        in_service: 'yes',
        is_blocked: 'no',
        source: 'osm',
        osm_ref: `way/${w.id}`,
        observed_date: today,
        verification_status: 'unverified',
        surveyor: '',
        waypoints: pts.slice(1, -1),
        notes: `OSM highway=${hw}`,
      });
    }
  }
  const footprints = [];
  for (const e of els) {
    if (e.type !== 'way' || !e.tags?.building) continue;
    const pts = (e.nodes || []).map(r => osmNodes.get(r)).filter(Boolean).map(p => [roundCoord(p.lat), roundCoord(p.lon)]);
    if (pts.length >= 3) {
      footprints.push({
        building_id: `OSM${e.id}`,
        name: e.tags.name || e.tags.ref || `Building ${e.id}`,
        osm_ref: `way/${e.id}`,
        polygon: pts,
      });
    }
  }
  return { nodes, edges, footprints };
}

// ============================================================================
// Browser Interactive Application
// ============================================================================
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function nodeIconSvg(role) {
  switch (role) {
    case 'entrance':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h5v16h-5M4 12h11m-4-4 4 4-4 4"/></svg>';
    case 'ramp':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18 21 8v10H3Z"/></svg>';
    case 'stairs':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19h4v-4h4v-4h4V7h4"/></svg>';
    case 'crossing':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h16"/></svg>';
    case 'landmark':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 4 9v11h16V9l-8-6Z"/></svg>';
    default:
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/></svg>';
  }
}

function downloadText(filename, content, mime = 'text/plain;charset=utf-8') {
  const blob = new Blob([content], { type: mime });
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

/**
 * Compute subtle visual curve offset for straight parallel edges sharing identical endpoints
 * so parallel stairs + ramp/road edges stay separately visible and clickable on the map.
 */
function offsetParallelPoints(pts, parallelIdx, parallelTotal) {
  if (parallelTotal <= 1 || pts.length !== 2) return pts;
  const [[lat1, lon1], [lat2, lon2]] = pts;
  const midLat = (lat1 + lat2) / 2;
  const midLon = (lon1 + lon2) / 2;
  const dLat = lat2 - lat1;
  const dLon = lon2 - lon1;
  const len = Math.hypot(dLat, dLon);
  if (len < 1e-7) return pts;
  const rank = parallelIdx - (parallelTotal - 1) / 2;
  if (Math.abs(rank) < 1e-6) return pts;
  const shift = Math.min(len * 0.18, 0.000045) * rank * 2;
  const perpLat = (-dLon / len) * shift;
  const perpLon = (dLat / len) * shift;
  return [pts[0], [midLat + perpLat, midLon + perpLon], pts[1]];
}

function initBrowserApp() {
  const mapEl = document.getElementById('osm-survey-map');
  if (!mapEl) return;

  let state = null;
  let loadedFromStorage = false;
  try {
    state = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (state && Array.isArray(state.nodes) && Array.isArray(state.edges)) {
      loadedFromStorage = true;
    } else {
      state = null;
    }
  } catch {
    state = null;
  }
  if (!state) {
    state = createPortalsOnlyState();
  }
  if (!state.session) state.session = createPortalsOnlyState().session;
  if (!state.buildings) state.buildings = createPortalsOnlyState().buildings;
  if (!Array.isArray(state.footprints)) state.footprints = [];

  let mode = 'select'; // 'select' | 'add-node' | 'add-edge' | 'split-edge'
  let addRole = 'junction';
  let selected = null; // { type: 'node' | 'edge', id: string }
  let pendingFromNodeId = null;
  let showLabels = true;
  let showFootprints = true;
  let basemapKey = 'osm';
  let colorMode = 'accessibility';
  let searchQuery = '';
  let inventoryFilter = 'all';

  const undoStack = [];
  const redoStack = [];

  let map = null;
  let tileLayers = {};
  let footprintLayer = null;
  let edgeLayer = null;
  let vertexLayer = null;
  let nodeLayer = null;
  let gpsMarker = null;
  let gpsCircle = null;
  let toastTimer = null;

  function cloneStateSnapshot() {
    return JSON.stringify({
      buildings: state.buildings,
      nodes: state.nodes,
      edges: state.edges,
    });
  }

  function updateHistoryButtons() {
    const btnUndo = document.getElementById('btn-undo');
    const btnRedo = document.getElementById('btn-redo');
    if (btnUndo) btnUndo.disabled = undoStack.length === 0;
    if (btnRedo) btnRedo.disabled = redoStack.length === 0;
  }

  function pushUndo() {
    undoStack.push(cloneStateSnapshot());
    if (undoStack.length > MAX_HISTORY) undoStack.shift();
    redoStack.length = 0;
    updateHistoryButtons();
  }

  function restoreSnapshot(snapJson) {
    const parsed = JSON.parse(snapJson);
    state.buildings = parsed.buildings;
    state.nodes = parsed.nodes;
    state.edges = parsed.edges;
    if (selected?.type === 'node' && !state.nodes.some(n => n.node_id === selected.id)) {
      selected = null;
    }
    if (selected?.type === 'edge' && !state.edges.some(e => e.edge_id === selected.id)) {
      selected = null;
    }
    saveState();
    redrawAll();
    renderEditor();
    renderBuildingMetaEditor();
  }

  function undo() {
    if (!undoStack.length) return;
    redoStack.push(cloneStateSnapshot());
    const prev = undoStack.pop();
    restoreSnapshot(prev);
    updateHistoryButtons();
    showToast('Undid last edit.');
  }

  function redo() {
    if (!redoStack.length) return;
    undoStack.push(cloneStateSnapshot());
    const nxt = redoStack.pop();
    restoreSnapshot(nxt);
    updateHistoryButtons();
    showToast('Redid edit.');
  }

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      const tag = document.getElementById('osm-autosave-status');
      if (tag) {
        const now = new Date();
        tag.textContent = `Saved ${String(now.getHours()).padStart(2, '0')}:${String(
          now.getMinutes()
        ).padStart(2, '0')}`;
      }
    } catch {
      // Ignore quota errors
    }
  }

  function showToast(msg) {
    const el = document.getElementById('osm-survey-toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.hidden = true;
    }, 3600);
  }

  function edgeStrokeStyle(edge, isSelected) {
    if (isSelected) {
      return { color: '#76243c', weight: 6, opacity: 1, dashArray: null };
    }
    if (colorMode === 'verification') {
      if (edge.verification_status === 'verified') {
        return { color: '#276345', weight: 4.2, opacity: 0.92, dashArray: null };
      }
      if (edge.verification_status === 'disputed') {
        return { color: '#b43c3c', weight: 4.2, opacity: 0.92, dashArray: '6 5' };
      }
      return { color: '#b47218', weight: 3.6, opacity: 0.85, dashArray: '6 5' };
    }
    if (colorMode === 'cover') {
      if (edge.covered === 'yes') return { color: '#277464', weight: 4.4, opacity: 0.92, dashArray: null };
      if (edge.covered === 'partial') return { color: '#c77d14', weight: 4.0, opacity: 0.9, dashArray: '8 4' };
      if (edge.covered === 'no') return { color: '#b43c3c', weight: 3.8, opacity: 0.88, dashArray: null };
      return { color: '#64748b', weight: 3.4, opacity: 0.78, dashArray: '5 5' };
    }
    // Default: Accessibility color coding
    const flags = classifyEdgeRuleFlags(edge);
    if (flags.some(f => f.severity === 'hard')) {
      return {
        color: '#b43c3c',
        weight: 4.2,
        opacity: 0.92,
        dashArray: edge.is_blocked === 'yes' || edge.in_service === 'no' ? '5 5' : null,
      };
    }
    if (edge.edge_type === 'ramp' || flags.some(f => f.severity === 'caution')) {
      return { color: '#c77d14', weight: 4.0, opacity: 0.9, dashArray: null };
    }
    if (edge.source === 'osm' && edge.verification_status === 'unverified') {
      return { color: '#475569', weight: 3.6, opacity: 0.82, dashArray: '6 5' };
    }
    return { color: '#277464', weight: 4.2, opacity: 0.92, dashArray: null };
  }

  function updateConnectBanner() {
    const banner = document.getElementById('osm-connect-banner');
    const txt = document.getElementById('osm-connect-banner-text');
    if (!banner || !txt) return;
    if (mode === 'add-edge' && pendingFromNodeId) {
      banner.hidden = false;
      txt.textContent = `Connecting from ${pendingFromNodeId} → tap target node on the map`;
      return;
    }
    if (mode === 'split-edge') {
      banner.hidden = false;
      txt.textContent = 'Split mode: tap any edge line to insert a junction node';
      return;
    }
    banner.hidden = true;
  }

  function setMode(nextMode) {
    mode = nextMode;
    if (mode !== 'add-edge') pendingFromNodeId = null;
    document.querySelectorAll('.osm-modes .survey-mode-btn').forEach(btn => {
      const active = btn.dataset.mode === mode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    const roleBar = document.getElementById('osm-role-bar');
    if (roleBar) roleBar.hidden = mode !== 'add-node';
    mapEl.classList.toggle('is-crosshair', mode === 'add-node');
    mapEl.classList.toggle('is-split', mode === 'split-edge');
    const hint = document.getElementById('osm-mode-hint');
    if (hint) {
      if (mode === 'select') {
        hint.textContent =
          'Tap any point or path to edit it. Drag pins to refine positions, or drag white dots on a selected path to curve it.';
      } else if (mode === 'add-node') {
        hint.textContent = `Tap anywhere on the map to add a new ${ROLE_META[addRole].label}.`;
      } else if (mode === 'add-edge') {
        hint.textContent =
          'Tap the start point, then tap the end point to draw a path (you can draw parallel stairs and ramp paths between the same two points).';
      } else if (mode === 'split-edge') {
        hint.textContent =
          'Tap anywhere along a path to insert a junction point and split it into two segments.';
      }
    }
    updateConnectBanner();
    redrawAll();
  }

  function setAddRole(role) {
    if (!ROLE_META[role]) return;
    addRole = role;
    document.querySelectorAll('#osm-role-bar .role-chip').forEach(btn => {
      const active = btn.dataset.role === addRole;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    if (mode !== 'add-node') {
      setMode('add-node');
    } else {
      const hint = document.getElementById('osm-mode-hint');
      if (hint) {
        hint.textContent = `Tap anywhere on the map to add a new ${ROLE_META[addRole].label}.`;
      }
    }
  }

  function jumpToZone(zoneKey) {
    const zone = UTM_ZONES[zoneKey] || UTM_ZONES.all;
    document.querySelectorAll('.osm-zone-chip').forEach(btn => {
      btn.classList.toggle('is-active', btn.dataset.zone === zoneKey);
    });
    if (!map) return;
    if (!zone.bounds) {
      fitAllNodes();
    } else {
      map.fitBounds(zone.bounds, { padding: [36, 36], maxZoom: 18 });
    }
  }

  function jumpToNextUnverified(excludeEdgeId = null) {
    const center = map ? map.getCenter() : { lat: 1.563941, lng: 103.638064 };
    const nxt = findNearestUnverifiedEdge(state, center.lat, center.lng, excludeEdgeId);
    if (!nxt) {
      showToast('All paths on this map are verified!');
      return false;
    }
    focusEdge(nxt.edge_id);
    showToast(`Jumped to next unverified path: ${nxt.edge_id}`);
    return true;
  }

  function applyBasemap(key) {
    if (!map || !tileLayers[key]) return;
    basemapKey = key;
    for (const [k, layer] of Object.entries(tileLayers)) {
      if (k === key) {
        if (!map.hasLayer(layer)) layer.addTo(map);
      } else if (map.hasLayer(layer)) {
        map.removeLayer(layer);
      }
    }
    document.querySelectorAll('.osm-top-controls [data-basemap]').forEach(btn => {
      const active = btn.dataset.basemap === key;
      btn.classList.toggle('is-open', active);
      btn.setAttribute('aria-pressed', String(active));
    });
  }

  function fitAllNodes() {
    if (!map || !state.nodes.length) return;
    const bounds = L.latLngBounds(state.nodes.map(n => [Number(n.lat), Number(n.lon)]));
    map.fitBounds(bounds, { padding: [52, 52], maxZoom: 18, animate: false });
  }

  function updateStatsAndAudit() {
    const audit = auditOutdoorGraph(state);
    const countsEl = document.getElementById('osm-stat-counts');
    const verEl = document.getElementById('osm-stat-verified');
    const progressEl = document.getElementById('osm-progress-fill');
    const badgeEl = document.getElementById('osm-audit-badge');
    const compEl = document.getElementById('osm-completeness-badge');
    const warnEl = document.getElementById('osm-audit-warnings');

    if (countsEl) {
      countsEl.textContent = `${state.nodes.length} points · ${state.edges.length} paths`;
    }
    if (verEl) {
      const vCount = state.edges.filter(e => e.verification_status === 'verified').length;
      verEl.textContent = `${vCount}/${state.edges.length} verified (${audit.verifiedPct}%)`;
    }
    if (progressEl) {
      progressEl.style.width = `${audit.verifiedPct}%`;
    }
    if (badgeEl) {
      badgeEl.textContent = audit.badgeText;
      badgeEl.className = `audit-badge ${audit.ok ? 'is-ok' : 'is-warn'}`;
    }
    if (compEl) {
      compEl.textContent = `Fields filled: ${audit.completenessPct}%`;
    }
    if (warnEl) {
      if (audit.warnings.length) {
        warnEl.hidden = false;
        warnEl.innerHTML = audit.warnings
          .slice(0, 6)
          .map(w => `<li>${escapeHtml(w)}</li>`)
          .join('');
      } else {
        warnEl.hidden = true;
        warnEl.innerHTML = '';
      }
    }
  }

  function redrawFootprints() {
    if (!footprintLayer) return;
    footprintLayer.clearLayers();
    if (!showFootprints || !Array.isArray(state.footprints)) return;

    for (const fp of state.footprints) {
      if (!Array.isArray(fp.polygon) || fp.polygon.length < 3) continue;
      const poly = L.polygon(fp.polygon, {
        color: '#76243c',
        weight: 1.5,
        opacity: 0.65,
        dashArray: '4 4',
        fillColor: '#76243c',
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(footprintLayer);
      if (showLabels && fp.name) {
        poly.bindTooltip(fp.name, {
          direction: 'center',
          opacity: 0.85,
          className: 's-edge-label',
        });
      }
    }
  }

  function redrawVertexHandles() {
    if (!vertexLayer) return;
    vertexLayer.clearLayers();
    if (mode !== 'select' || selected?.type !== 'edge') return;

    const edge = state.edges.find(e => e.edge_id === selected.id);
    if (!edge) return;
    const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
    const pts = edgePolylinePoints(edge, nodeById);
    if (pts.length < 2) return;

    // Semi-transparent '+' midpoint handles to insert curved waypoints
    for (let segIdx = 0; segIdx < pts.length - 1; segIdx++) {
      const midLat = roundCoord((pts[segIdx][0] + pts[segIdx + 1][0]) / 2);
      const midLon = roundCoord((pts[segIdx][1] + pts[segIdx + 1][1]) / 2);
      const midIcon = L.divIcon({
        className: 'osm-vertex-icon',
        html: '<div class="osm-midpoint-dot" title="Click to add bend vertex">+</div>',
        iconSize: [0, 0],
      });
      const midMarker = L.marker([midLat, midLon], { icon: midIcon, zIndexOffset: 300 }).addTo(
        vertexLayer
      );
      midMarker.on('click', ev => {
        L.DomEvent.stopPropagation(ev);
        pushUndo();
        const wps = normalizeWaypoints(edge.waypoints);
        wps.splice(segIdx, 0, [midLat, midLon]);
        edge.waypoints = wps;
        edge.distance_m = Math.max(
          0.5,
          polylineLengthMeters(edgePolylinePoints(edge, nodeById))
        );
        saveState();
        redrawAll();
        renderEditor();
        showToast(`Inserted curve waypoint #${segIdx + 1} on ${edge.edge_id}. Drag it to shape.`);
      });
    }

    // Draggable vertex handles for existing intermediate waypoints
    const wps = normalizeWaypoints(edge.waypoints);
    wps.forEach((wp, idx) => {
      const icon = L.divIcon({
        className: 'osm-vertex-icon',
        html: `<div class="osm-vertex-dot" title="Drag to reshape curve · Right-click or double-click to remove"></div>`,
        iconSize: [0, 0],
      });
      const marker = L.marker([wp[0], wp[1]], {
        icon,
        draggable: true,
        zIndexOffset: 400,
      }).addTo(vertexLayer);

      marker.on('dragstart', () => {
        pushUndo();
      });
      marker.on('drag', ev => {
        const pos = ev.target.getLatLng();
        edge.waypoints[idx] = [roundCoord(pos.lat), roundCoord(pos.lng)];
        redrawEdgesOnly();
      });
      marker.on('dragend', ev => {
        const pos = ev.target.getLatLng();
        edge.waypoints[idx] = [roundCoord(pos.lat), roundCoord(pos.lng)];
        edge.distance_m = Math.max(
          0.5,
          polylineLengthMeters(edgePolylinePoints(edge, nodeById))
        );
        saveState();
        redrawAll();
        renderEditor();
      });

      const removeWp = ev => {
        L.DomEvent.stopPropagation(ev);
        if (ev.originalEvent) ev.originalEvent.preventDefault();
        pushUndo();
        edge.waypoints.splice(idx, 1);
        edge.distance_m = Math.max(
          0.5,
          polylineLengthMeters(edgePolylinePoints(edge, nodeById))
        );
        saveState();
        redrawAll();
        renderEditor();
        showToast(`Removed waypoint #${idx + 1} from ${edge.edge_id}.`);
      };
      marker.on('dblclick', removeWp);
      marker.on('contextmenu', removeWp);
    });
  }

  function redrawEdgesOnly() {
    if (!edgeLayer) return;
    edgeLayer.clearLayers();
    const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));

    // Group edges by unordered endpoint pair so straight parallel edges curve cleanly apart
    const pairCounts = new Map();
    const pairSeen = new Map();
    for (const e of state.edges) {
      if (normalizeWaypoints(e.waypoints).length > 0) continue;
      const key = [e.from_node, e.to_node].sort().join('||');
      pairCounts.set(key, (pairCounts.get(key) || 0) + 1);
    }

    for (const e of state.edges) {
      const rawPts = edgePolylinePoints(e, nodeById);
      if (rawPts.length < 2) continue;

      let drawPts = rawPts;
      if (normalizeWaypoints(e.waypoints).length === 0) {
        const key = [e.from_node, e.to_node].sort().join('||');
        const total = pairCounts.get(key) || 1;
        const idx = pairSeen.get(key) || 0;
        pairSeen.set(key, idx + 1);
        drawPts = offsetParallelPoints(rawPts, idx, total);
      }

      const isSel = selected?.type === 'edge' && selected.id === e.edge_id;
      const style = edgeStrokeStyle(e, isSel);

      // Subtle white casing for readability over Satellite & OSM streets
      L.polyline(drawPts, {
        color: '#ffffff',
        weight: style.weight + 2.8,
        opacity: isSel ? 0.95 : 0.72,
        interactive: false,
      }).addTo(edgeLayer);

      const line = L.polyline(drawPts, style).addTo(edgeLayer);

      // Wide invisible hit area so tapping lines on mobile touchscreens is easy
      const hitLine = L.polyline(drawPts, {
        color: '#000000',
        weight: 18,
        opacity: 0,
      }).addTo(edgeLayer);

      if (showLabels) {
        const label = `${e.edge_id} · ${e.distance_m}m`;
        line.bindTooltip(label, {
          permanent: isSel,
          sticky: !isSel,
          direction: 'center',
          className: 's-edge-label',
        });
      }

      const handleLineClick = ev => {
        L.DomEvent.stopPropagation(ev);
        if (mode === 'split-edge') {
          pushUndo();
          const res = splitEdgeAtPoint(state, e.edge_id, ev.latlng.lat, ev.latlng.lng);
          if (res) {
            selected = { type: 'node', id: res.node.node_id };
            saveState();
            redrawAll();
            renderEditor();
            showToast(
              `Split ${e.edge_id} into ${res.edges[0].edge_id} & ${res.edges[1].edge_id} at ${res.node.node_id}.`
            );
          }
          return;
        }
        if (mode === 'add-node' || mode === 'add-edge') return;
        selected = { type: 'edge', id: e.edge_id };
        redrawAll();
        renderEditor();
      };

      line.on('click', handleLineClick);
      hitLine.on('click', handleLineClick);
    }
  }

  function redrawNodesOnly() {
    if (!nodeLayer) return;
    nodeLayer.clearLayers();

    for (const n of state.nodes) {
      const isSel = selected?.type === 'node' && selected.id === n.node_id;
      const isPending = mode === 'add-edge' && pendingFromNodeId === n.node_id;
      const role = n.role || (n.node_type === 'entrance' ? 'entrance' : 'junction');
      const isOsmPlain = n.source === 'osm' && n.node_type === 'junction' && !n.selectable;
      const verClass = n.verification_status === 'verified' ? 'is-verified-ring' : '';
      const shortTag =
        n.node_type === 'entrance' || n.selectable
          ? `${n.node_id}`
          : n.node_id.replace(/^OSM(\d{4})\d+$/, 'OSM…$1');

      const tagHtml =
        showLabels && (isSel || isPending || n.node_type === 'entrance' || n.selectable)
          ? `<span class="s-pin-tag">${escapeHtml(shortTag)}</span>`
          : '';

      const icon = L.divIcon({
        className: 's-node-icon',
        html: `<div class="s-pin role-${escapeHtml(role)} ${
          isOsmPlain ? 'is-osm-node' : ''
        } ${verClass} ${isSel ? 'is-selected' : ''} ${
          isPending ? 'is-pending-from' : ''
        }">${nodeIconSvg(role)}${tagHtml}</div>`,
        iconSize: [0, 0],
      });

      const marker = L.marker([Number(n.lat), Number(n.lon)], {
        icon,
        draggable: mode === 'select',
        zIndexOffset: isSel || isPending ? 500 : n.node_type === 'entrance' ? 200 : 80,
      }).addTo(nodeLayer);

      marker.bindTooltip(`${n.node_id}${n.name && n.name !== n.node_id ? ` · ${n.name}` : ''}`, {
        direction: 'top',
        offset: [0, -14],
        className: 's-edge-label',
      });

      marker.on('dragstart', () => {
        pushUndo();
      });
      marker.on('drag', ev => {
        const pos = ev.target.getLatLng();
        n.lat = roundCoord(pos.lat);
        n.lon = roundCoord(pos.lng);
        redrawEdgesOnly();
      });
      marker.on('dragend', ev => {
        const pos = ev.target.getLatLng();
        n.lat = roundCoord(pos.lat);
        n.lon = roundCoord(pos.lng);
        const nodeById = new Map(state.nodes.map(item => [item.node_id, item]));
        let adjusted = 0;
        for (const e of state.edges) {
          if (e.from_node === n.node_id || e.to_node === n.node_id) {
            const adm = computeEdgeAdmissibility(e, nodeById);
            if (!adm.admissible) {
              e.distance_m = Math.max(adm.polylineM, Math.ceil(adm.straightM * 10) / 10);
              adjusted++;
            }
          }
        }
        saveState();
        redrawAll();
        if (selected?.type === 'node' && selected.id === n.node_id) renderEditor();
        showToast(
          adjusted
            ? `Moved ${n.node_id} (auto-raised ${adjusted} edge distance(s) for A* admissibility).`
            : `Moved ${n.node_id} to ${n.lat.toFixed(6)}, ${n.lon.toFixed(6)}.`
        );
      });

      marker.on('click', ev => {
        L.DomEvent.stopPropagation(ev);
        if (mode === 'add-edge') {
          if (!pendingFromNodeId) {
            pendingFromNodeId = n.node_id;
            updateConnectBanner();
            redrawAll();
            return;
          }
          if (pendingFromNodeId === n.node_id) {
            pendingFromNodeId = null;
            updateConnectBanner();
            redrawAll();
            showToast('Edge connection cancelled.');
            return;
          }
          const srcNode = state.nodes.find(item => item.node_id === pendingFromNodeId);
          if (!srcNode) {
            pendingFromNodeId = null;
            updateConnectBanner();
            return;
          }
          pushUndo();
          const straight = haversineMeters(
            Number(srcNode.lat),
            Number(srcNode.lon),
            Number(n.lat),
            Number(n.lon)
          );
          const dist = Math.max(1.0, Math.round(straight * 1.03 * 10) / 10);
          const eid = nextSequentialId('OUT_E', new Set(state.edges.map(e => e.edge_id)), 2);
          const newEdge = sanitizeEdgeRecord({
            edge_id: eid,
            from_node: srcNode.node_id,
            to_node: n.node_id,
            edge_type: 'walkway',
            distance_m: dist,
            source: 'field_survey',
            observed_date: state.session.observed_date,
            verification_status: state.session.verification_status,
            surveyor: state.session.surveyor,
            waypoints: [],
          });
          state.edges.push(newEdge);
          pendingFromNodeId = null;
          selected = { type: 'edge', id: eid };
          saveState();
          updateConnectBanner();
          redrawAll();
          renderEditor();
          showToast(`Created edge ${eid} (${dist} m).`);
          return;
        }

        selected = { type: 'node', id: n.node_id };
        redrawAll();
        renderEditor();
      });
    }
  }

  function redrawAll() {
    redrawFootprints();
    redrawEdgesOnly();
    redrawNodesOnly();
    redrawVertexHandles();
    updateStatsAndAudit();
  }

  function focusNode(nodeId) {
    const n = state.nodes.find(item => item.node_id === nodeId);
    if (!n) return;
    selected = { type: 'node', id: n.node_id };
    if (map) map.setView([Number(n.lat), Number(n.lon)], Math.max(map.getZoom(), 18));
    redrawAll();
    renderEditor();
  }

  function focusEdge(edgeId) {
    const e = state.edges.find(item => item.edge_id === edgeId);
    if (!e) return;
    const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
    const pts = edgePolylinePoints(e, nodeById);
    selected = { type: 'edge', id: e.edge_id };
    if (map && pts.length >= 2) {
      map.fitBounds(L.latLngBounds(pts), { padding: [70, 70], maxZoom: 19 });
    }
    redrawAll();
    renderEditor();
  }

  function renderEditor() {
    const host = document.getElementById('osm-editor-host');
    if (!host) return;

    if (selected?.type === 'node') {
      const node = state.nodes.find(n => n.node_id === selected.id);
      if (node) {
        renderNodeEditor(host, node);
        return;
      }
    }
    if (selected?.type === 'edge') {
      const edge = state.edges.find(e => e.edge_id === selected.id);
      if (edge) {
        renderEdgeEditor(host, edge);
        return;
      }
    }
    renderInventoryExplorer(host);
  }

  function renderInventoryExplorer(host) {
    const q = searchQuery.trim().toLowerCase();
    const filterMatch = (kind, item) => {
      const hay =
        kind === 'node'
          ? `${item.node_id} ${item.name} ${item.building_id} ${item.osm_ref} ${item.notes}`.toLowerCase()
          : `${item.edge_id} ${item.from_node} ${item.to_node} ${item.edge_type} ${item.osm_ref} ${item.notes}`.toLowerCase();
      if (q && !hay.includes(q)) return false;
      if (inventoryFilter === 'entrances') {
        return kind === 'node' && (item.node_type === 'entrance' || item.role === 'entrance');
      }
      if (inventoryFilter === 'unverified') {
        return item.verification_status !== 'verified';
      }
      if (inventoryFilter === 'barriers') {
        return kind === 'edge' && !isStepFreeWheelchairEdge(item);
      }
      if (inventoryFilter === 'osm') {
        return item.source === 'osm';
      }
      return true;
    };

    const matchedNodes = state.nodes.filter(n => filterMatch('node', n));
    const matchedEdges = state.edges.filter(e => filterMatch('edge', e));

    host.innerHTML = `
      <section class="survey-card">
        <div class="survey-card-header">
          <h2>Browse &amp; search graph</h2>
          <span class="tag-pill">${matchedNodes.length}N · ${matchedEdges.length}E</span>
        </div>
        <div class="osm-search-row">
          <input id="osm-search-input" type="text" value="${escapeHtml(searchQuery)}" placeholder="Search ID, name, OSM way/node…" aria-label="Search nodes and edges">
          ${searchQuery ? '<button type="button" class="s-btn s-btn-sm s-btn-outline" id="btn-clear-search">Clear</button>' : ''}
        </div>
        <div class="osm-filter-strip" role="group" aria-label="Filter graph inventory">
          ${[
            ['all', 'All'],
            ['entrances', 'Entrances'],
            ['unverified', 'Unverified'],
            ['barriers', 'Barriers'],
            ['osm', 'OSM'],
          ]
            .map(
              ([k, lbl]) =>
                `<button type="button" class="osm-filter-chip ${
                  inventoryFilter === k ? 'is-active' : ''
                }" data-filter="${k}">${lbl}</button>`
            )
            .join('')}
        </div>
        <p class="s-help">Click any node or edge below (or directly on the map) to inspect and edit.</p>
        <h3>Edges (${matchedEdges.length})</h3>
        <ul class="inventory-list">
          ${
            matchedEdges.length
              ? matchedEdges
                  .slice(0, 80)
                  .map(e => {
                    const flags = classifyEdgeRuleFlags(e);
                    const flagText = flags.length
                      ? ` · ${flags.map(f => f.label).join(', ')}`
                      : '';
                    return `
                      <li class="inventory-item">
                        <div class="inventory-item-main">
                          <strong>${escapeHtml(e.edge_id)} (${escapeHtml(e.edge_type)} · ${e.distance_m}m)</strong>
                          <span>${escapeHtml(e.from_node)} → ${escapeHtml(e.to_node)} · ${escapeHtml(
                            e.verification_status
                          )}${escapeHtml(flagText)}</span>
                        </div>
                        <button type="button" class="s-btn s-btn-sm s-btn-outline" data-pick-edge="${escapeHtml(
                          e.edge_id
                        )}">Edit</button>
                      </li>`;
                  })
                  .join('')
              : '<li class="s-help">No matching edges. Switch to mode <strong>3. + Edge</strong> to connect nodes.</li>'
          }
        </ul>
        <h3 style="margin-top:10px;">Nodes (${matchedNodes.length})</h3>
        <ul class="inventory-list">
          ${
            matchedNodes.length
              ? matchedNodes
                  .slice(0, 80)
                  .map(
                    n => `
                    <li class="inventory-item">
                      <div class="inventory-item-main">
                        <strong>${escapeHtml(n.name || n.node_id)}</strong>
                        <span>${escapeHtml(n.node_id)} · ${escapeHtml(n.node_type)}${
                          n.building_id ? ` · ${escapeHtml(n.building_id)}` : ''
                        } · ${escapeHtml(n.source)}</span>
                      </div>
                      <button type="button" class="s-btn s-btn-sm s-btn-outline" data-pick-node="${escapeHtml(
                        n.node_id
                      )}">Edit</button>
                    </li>`
                  )
                  .join('')
              : '<li class="s-help">No matching nodes.</li>'
          }
        </ul>
      </section>
    `;

    const searchInput = host.querySelector('#osm-search-input');
    searchInput?.addEventListener('input', ev => {
      searchQuery = ev.target.value;
      renderInventoryExplorer(host);
      const nextInput = host.querySelector('#osm-search-input');
      if (nextInput) {
        nextInput.focus();
        nextInput.setSelectionRange(searchQuery.length, searchQuery.length);
      }
    });
    host.querySelector('#btn-clear-search')?.addEventListener('click', () => {
      searchQuery = '';
      renderInventoryExplorer(host);
    });
    host.querySelectorAll('[data-filter]').forEach(btn => {
      btn.addEventListener('click', () => {
        inventoryFilter = btn.dataset.filter;
        renderInventoryExplorer(host);
      });
    });
    host.querySelectorAll('[data-pick-edge]').forEach(btn => {
      btn.addEventListener('click', () => focusEdge(btn.dataset.pickEdge));
    });
    host.querySelectorAll('[data-pick-node]').forEach(btn => {
      btn.addEventListener('click', () => focusNode(btn.dataset.pickNode));
    });
  }

  function renderNodeEditor(host, node) {
    const incidentEdges = state.edges.filter(
      e => e.from_node === node.node_id || e.to_node === node.node_id
    );
    const bldgOptions = ['', ...Object.keys(state.buildings || {})];
    if (node.building_id && !bldgOptions.includes(node.building_id)) {
      bldgOptions.push(node.building_id);
    }

    // Closest 8 other nodes for quick "Merge into nearby node" (e.g. snapping OSM node to N28_ENT)
    const nearbyNodes = state.nodes
      .filter(other => other.node_id !== node.node_id)
      .map(other => ({
        node: other,
        dist: haversineMeters(Number(node.lat), Number(node.lon), Number(other.lat), Number(other.lon)),
      }))
      .sort((a, b) => a.dist - b.dist)
      .slice(0, 12);

    host.innerHTML = `
      <section class="survey-card">
        <div class="survey-card-header">
          <div>
            <h2>Edit Point: ${escapeHtml(node.name || node.node_id)}</h2>
            <button type="button" class="s-btn s-btn-sm s-btn-subtle" id="btn-back-list" style="margin-top:4px;min-height:26px;">← Back to list</button>
          </div>
          <span class="tag-pill ${node.is_portal ? 'is-portal' : node.selectable ? 'is-dest' : ''}">
            ${node.is_portal ? 'Shared Portal' : node.source === 'osm' ? 'OSM Point' : 'Surveyed'}
          </span>
        </div>

        <div class="s-field">
          <label for="ne-name">Place / Point Name</label>
          <input id="ne-name" type="text" value="${escapeHtml(node.name)}" placeholder="e.g. Block N24 South Ramp Entrance">
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ne-type">Point Type</label>
            <select id="ne-type">
              <option value="entrance" ${node.node_type === 'entrance' ? 'selected' : ''}>Building entrance</option>
              <option value="junction" ${node.node_type === 'junction' ? 'selected' : ''}>Path junction / turn</option>
              <option value="building" ${node.node_type === 'building' ? 'selected' : ''}>Landmark / building</option>
              <option value="level" ${node.node_type === 'level' ? 'selected' : ''}>Indoor level hub</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ne-bldg">Building</label>
            <select id="ne-bldg">
              ${bldgOptions
                .map(
                  b =>
                    `<option value="${escapeHtml(b)}" ${
                      node.building_id === b ? 'selected' : ''
                    }>${b || '(Outdoor / walkway)'}</option>`
                )
                .join('')}
            </select>
          </div>
        </div>

        <label class="s-check-row">
          <input id="ne-selectable" type="checkbox" ${node.selectable ? 'checked' : ''}>
          <span>
            Show in route planner Start / Destination menu
            <small>Keep unchecked for ordinary footpath corners so the menu stays tidy.</small>
          </span>
        </label>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ne-status">Check status</label>
            <select id="ne-status">
              <option value="unverified" ${node.verification_status === 'unverified' ? 'selected' : ''}>Not checked yet</option>
              <option value="verified" ${node.verification_status === 'verified' ? 'selected' : ''}>Verified on site</option>
              <option value="disputed" ${node.verification_status === 'disputed' ? 'selected' : ''}>Needs double-check (disputed)</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ne-role">Map Icon</label>
            <select id="ne-role">
              ${Object.entries(ROLE_META)
                .map(
                  ([k, meta]) =>
                    `<option value="${k}" ${node.role === k ? 'selected' : ''}>${escapeHtml(
                      meta.label
                    )}</option>`
                )
                .join('')}
            </select>
          </div>
        </div>

        <div class="s-field">
          <label for="ne-notes">Field Notes</label>
          <textarea id="ne-notes" rows="2" placeholder="e.g. Ramp beside glass door, 1 low step at entrance…">${escapeHtml(node.notes)}</textarea>
        </div>

        <div class="s-btn-row">
          <button type="button" class="s-btn s-btn-primary" id="btn-node-save">Save Point</button>
          <button type="button" class="s-btn s-btn-outline" id="btn-node-connect">+ Draw Path From Here</button>
        </div>
        <div class="s-btn-row">
          <button type="button" class="s-btn s-btn-sm s-btn-outline" id="btn-node-gps">Move to My GPS</button>
          <button type="button" class="s-btn s-btn-sm s-btn-danger" id="btn-node-delete">Delete Point</button>
        </div>

        <details class="osm-advanced-details" style="margin-top:10px;">
          <summary>More details (ID: ${escapeHtml(node.node_id)}, lat/lon, merge duplicate)</summary>
          <div class="survey-grid-2">
            <div class="s-field">
              <label for="ne-id">Point ID</label>
              <input id="ne-id" type="text" value="${escapeHtml(node.node_id)}">
            </div>
            <div class="s-field">
              <label for="ne-level">Floor level (0 = outdoor)</label>
              <input id="ne-level" type="number" min="0" max="10" value="${Number(node.level || 0)}">
            </div>
          </div>
          <div class="survey-grid-2">
            <div class="s-field">
              <label for="ne-lat">Latitude</label>
              <input id="ne-lat" type="number" step="0.000001" value="${Number(node.lat).toFixed(6)}">
            </div>
            <div class="s-field">
              <label for="ne-lon">Longitude</label>
              <input id="ne-lon" type="number" step="0.000001" value="${Number(node.lon).toFixed(6)}">
            </div>
          </div>
          <div class="survey-grid-2">
            <div class="s-field">
              <label for="ne-source">Data source</label>
              <select id="ne-source">
                <option value="field_survey" ${node.source === 'field_survey' ? 'selected' : ''}>field_survey</option>
                <option value="osm" ${node.source === 'osm' ? 'selected' : ''}>osm</option>
              </select>
            </div>
            <div class="s-field">
              <label for="ne-date">Observed date</label>
              <input id="ne-date" type="date" value="${escapeHtml(node.observed_date || state.session.observed_date)}">
            </div>
          </div>
          <div class="s-field">
            <label for="ne-osm-ref">OSM Reference</label>
            <input id="ne-osm-ref" type="text" value="${escapeHtml(node.osm_ref)}" placeholder="e.g. node/8556744205">
          </div>
          ${
            nearbyNodes.length
              ? `
            <div class="osm-waypoint-box" style="margin-top:6px;">
              <div class="osm-waypoint-header">
                <strong>Combine with a nearby point</strong>
              </div>
              <p class="s-help">Snaps a duplicate OSM corner onto a building entrance and keeps all connected paths.</p>
              <div class="osm-merge-row">
                <select id="ne-merge-target" aria-label="Target point to merge into">
                  ${nearbyNodes
                    .map(
                      item =>
                        `<option value="${escapeHtml(item.node.node_id)}">${escapeHtml(
                          item.node.node_id
                        )} (${item.dist.toFixed(1)}m) ${
                          item.node.name !== item.node.node_id ? '· ' + escapeHtml(item.node.name) : ''
                        }</option>`
                    )
                    .join('')}
                </select>
                <button type="button" class="s-btn s-btn-sm s-btn-outline" id="btn-node-merge">Merge</button>
              </div>
            </div>`
              : ''
          }
        </details>

        <h3 style="margin-top:10px;">Connected Paths (${incidentEdges.length})</h3>
        <ul class="inventory-list">
          ${
            incidentEdges.length
              ? incidentEdges
                  .map(e => {
                    const other = e.from_node === node.node_id ? e.to_node : e.from_node;
                    return `
                      <li class="inventory-item">
                        <div class="inventory-item-main">
                          <strong>${escapeHtml(e.edge_id)} ↔ ${escapeHtml(other)}</strong>
                          <span>${escapeHtml(e.edge_type)} · ${e.distance_m}m · ${escapeHtml(
                            e.verification_status
                          )}</span>
                        </div>
                        <button type="button" class="s-btn s-btn-sm s-btn-outline" data-jump-edge="${escapeHtml(
                          e.edge_id
                        )}">Edit</button>
                      </li>`;
                  })
                  .join('')
              : '<li class="s-help">No connected paths yet. Tap <strong>+ Draw Path From Here</strong> above.</li>'
          }
        </ul>
      </section>
    `;

    host.querySelector('#btn-back-list')?.addEventListener('click', () => {
      selected = null;
      redrawAll();
      renderEditor();
    });

    host.querySelector('#btn-node-save')?.addEventListener('click', () => {
      const nextId = host.querySelector('#ne-id').value.trim();
      const nextLat = Number(host.querySelector('#ne-lat').value);
      const nextLon = Number(host.querySelector('#ne-lon').value);
      if (!nextId) {
        showToast('Node ID cannot be empty.');
        return;
      }
      if (!Number.isFinite(nextLat) || !Number.isFinite(nextLon) || Math.abs(nextLat) > 90 || Math.abs(nextLon) > 180) {
        showToast('Please enter valid WGS84 latitude and longitude.');
        return;
      }

      pushUndo();
      if (nextId !== node.node_id) {
        const res = renameNodeId(state, node.node_id, nextId);
        if (!res.ok) {
          undoStack.pop();
          updateHistoryButtons();
          showToast(`Node ID "${nextId}" already exists.`);
          return;
        }
        selected = { type: 'node', id: nextId };
      }

      node.node_type = host.querySelector('#ne-type').value;
      node.name = host.querySelector('#ne-name').value.trim() || node.node_id;
      node.selectable = host.querySelector('#ne-selectable').checked;
      node.building_id = host.querySelector('#ne-bldg').value;
      node.level = Number(host.querySelector('#ne-level').value) || 0;
      node.role = host.querySelector('#ne-role').value;
      node.lat = roundCoord(nextLat);
      node.lon = roundCoord(nextLon);
      node.source = host.querySelector('#ne-source').value;
      node.verification_status = host.querySelector('#ne-status').value;
      node.observed_date = host.querySelector('#ne-date').value;
      node.osm_ref = host.querySelector('#ne-osm-ref').value.trim();
      node.notes = host.querySelector('#ne-notes').value.trim();

      saveState();
      redrawAll();
      renderEditor();
      showToast(`Saved node ${node.node_id}.`);
    });

    host.querySelector('#btn-node-connect')?.addEventListener('click', () => {
      setMode('add-edge');
      pendingFromNodeId = node.node_id;
      updateConnectBanner();
      redrawAll();
    });

    host.querySelector('#btn-node-gps')?.addEventListener('click', () => {
      if (!navigator.geolocation) {
        showToast('Browser geolocation is unavailable.');
        return;
      }
      navigator.geolocation.getCurrentPosition(
        pos => {
          pushUndo();
          node.lat = roundCoord(pos.coords.latitude);
          node.lon = roundCoord(pos.coords.longitude);
          node.source = 'field_survey';
          saveState();
          redrawAll();
          renderEditor();
          if (map) map.setView([node.lat, node.lon], Math.max(map.getZoom(), 18));
          showToast(
            `Snapped ${node.node_id} to GPS (±${Math.round(pos.coords.accuracy)} m). Fine-tune on satellite view.`
          );
        },
        err => showToast(`GPS unavailable: ${err.message}`),
        { enableHighAccuracy: true, timeout: 10000 }
      );
    });

    host.querySelector('#btn-node-merge')?.addEventListener('click', () => {
      const targetId = host.querySelector('#ne-merge-target')?.value;
      if (!targetId) return;
      pushUndo();
      const res = mergeNodes(state, node.node_id, targetId);
      if (res.ok) {
        selected = { type: 'node', id: targetId };
        saveState();
        redrawAll();
        renderEditor();
        showToast(
          `Merged ${node.node_id} into ${targetId} (${res.rewired} edge(s) re-wired, ${res.dropped} self-loop dropped).`
        );
      }
    });

    host.querySelector('#btn-node-delete')?.addEventListener('click', () => {
      const deletedId = node.node_id;
      pushUndo();
      state.nodes = state.nodes.filter(n => n.node_id !== deletedId);
      state.edges = state.edges.filter(
        e => e.from_node !== deletedId && e.to_node !== deletedId
      );
      selected = null;
      saveState();
      redrawAll();
      renderEditor();
      showToast(`Deleted node ${deletedId} and its ${incidentEdges.length} edge(s). Press Undo to restore.`);
    });

    host.querySelectorAll('[data-jump-edge]').forEach(btn => {
      btn.addEventListener('click', () => focusEdge(btn.dataset.jumpEdge));
    });
  }

  function renderEdgeEditor(host, edge) {
    const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
    const adm = computeEdgeAdmissibility(edge, nodeById);
    const ruleFlags = classifyEdgeRuleFlags(edge);
    const wps = normalizeWaypoints(edge.waypoints);

    const nodeOptions = state.nodes
      .map(n => {
        const lbl = n.name && n.name !== n.node_id ? `${n.node_id} · ${n.name}` : n.node_id;
        return { id: n.node_id, lbl };
      })
      .sort((a, b) => a.id.localeCompare(b.id));

    host.innerHTML = `
      <section class="survey-card">
        <div class="survey-card-header">
          <div>
            <h2>Edit Path: ${escapeHtml(edge.edge_id)}</h2>
            <button type="button" class="s-btn s-btn-sm s-btn-subtle" id="btn-back-list" style="margin-top:4px;min-height:26px;">← Back to list</button>
          </div>
          <span class="tag-pill">${edge.verification_status === 'verified' ? 'Verified ✓' : 'Not checked'}</span>
        </div>

        <div class="osm-rule-flags">
          ${
            ruleFlags.length
              ? ruleFlags
                  .map(
                    f =>
                      `<span class="osm-rule-pill ${
                        f.severity === 'caution' ? 'is-caution' : ''
                      }">${escapeHtml(f.label)}</span>`
                  )
                  .join('')
              : '<span class="osm-rule-pill is-ok">Wheelchair-friendly (no hard barriers recorded)</span>'
          }
        </div>

        ${
          !adm.admissible
            ? `<div class="s-warn-inline">Distance (${edge.distance_m}m) is shorter than the map straight line (${adm.straightM}m). Tap <strong>Use ${adm.polylineM}m</strong> below to fix.</div>`
            : ''
        }

        <div class="edge-preset-strip" aria-label="Quick path type presets">
          ${Object.entries(EDGE_PRESETS)
            .map(
              ([k, p]) =>
                `<button type="button" class="edge-preset-btn" data-edge-preset="${k}">${escapeHtml(
                  p.label
                )}</button>`
            )
            .join('')}
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ee-type">Path Type</label>
            <select id="ee-type">
              <option value="walkway" ${edge.edge_type === 'walkway' ? 'selected' : ''}>Footpath / walkway</option>
              <option value="ramp" ${edge.edge_type === 'ramp' ? 'selected' : ''}>Accessibility ramp</option>
              <option value="stairs" ${edge.edge_type === 'stairs' ? 'selected' : ''}>Stairs / steps</option>
              <option value="bridge" ${edge.edge_type === 'bridge' ? 'selected' : ''}>Connecting bridge</option>
              <option value="road" ${edge.edge_type === 'road' ? 'selected' : ''}>Campus road / parking</option>
              <option value="corridor" ${edge.edge_type === 'corridor' ? 'selected' : ''}>Building corridor</option>
              <option value="lift" ${edge.edge_type === 'lift' ? 'selected' : ''}>Lift / elevator</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ee-dist">Walked length (m)</label>
            <input id="ee-dist" type="number" step="0.1" min="0.5" value="${edge.distance_m}">
          </div>
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ee-stairs">Any steps? (even 1 step = Yes)</label>
            <select id="ee-stairs">
              <option value="" ${edge.stairs === '' ? 'selected' : ''}>Not checked yet</option>
              <option value="no" ${edge.stairs === 'no' ? 'selected' : ''}>No steps (step-free)</option>
              <option value="yes" ${edge.stairs === 'yes' ? 'selected' : ''}>Yes — has steps</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ee-steps">Number of steps</label>
            <input id="ee-steps" type="number" min="0" placeholder="Leave blank if none" value="${escapeHtml(edge.stair_count)}">
          </div>
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ee-width">Narrowest width (m)</label>
            <input id="ee-width" type="number" step="0.01" min="0.3" max="50" placeholder="e.g. 1.50 (<0.815 blocks WC)" value="${escapeHtml(edge.width_m)}">
          </div>
          <div class="s-field">
            <label for="ee-slope">Steepest slope (°)</label>
            <input id="ee-slope" type="number" step="0.1" min="0" max="45" placeholder="e.g. 2.5 (>8° blocks WC)" value="${escapeHtml(edge.slope_deg)}">
          </div>
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ee-kerb">Roadside kerb / step lip</label>
            <select id="ee-kerb">
              <option value="" ${edge.kerb === '' ? 'selected' : ''}>Not checked yet</option>
              <option value="none" ${edge.kerb === 'none' ? 'selected' : ''}>No kerb (flat / flush)</option>
              <option value="cut" ${edge.kerb === 'cut' ? 'selected' : ''}>Dropped / cut kerb (ramp)</option>
              <option value="uncut" ${edge.kerb === 'uncut' ? 'selected' : ''}>Raised kerb (blocks wheelchair)</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ee-ramp">Is there a ramp?</label>
            <select id="ee-ramp">
              <option value="" ${edge.ramp === '' ? 'selected' : ''}>Not checked yet</option>
              <option value="no" ${edge.ramp === 'no' ? 'selected' : ''}>No</option>
              <option value="yes" ${edge.ramp === 'yes' ? 'selected' : ''}>Yes</option>
            </select>
          </div>
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ee-covered">Roof / rain shelter</label>
            <select id="ee-covered">
              <option value="" ${edge.covered === '' ? 'selected' : ''}>Not checked yet</option>
              <option value="yes" ${edge.covered === 'yes' ? 'selected' : ''}>Fully covered</option>
              <option value="partial" ${edge.covered === 'partial' ? 'selected' : ''}>Partial (open sides / gaps)</option>
              <option value="no" ${edge.covered === 'no' ? 'selected' : ''}>Open sky (no roof)</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ee-surface">Ground surface</label>
            <select id="ee-surface">
              <option value="" ${edge.surface === '' ? 'selected' : ''}>Not checked yet</option>
              <option value="smooth_paved" ${edge.surface === 'smooth_paved' ? 'selected' : ''}>Smooth paved (asphalt / concrete)</option>
              <option value="tiles" ${edge.surface === 'tiles' ? 'selected' : ''}>Tiles / paving stones</option>
              <option value="rough_paved" ${edge.surface === 'rough_paved' ? 'selected' : ''}>Rough / cracked paving</option>
              <option value="gravel" ${edge.surface === 'gravel' ? 'selected' : ''}>Gravel / loose stones</option>
              <option value="grass" ${edge.surface === 'grass' ? 'selected' : ''}>Grass</option>
              <option value="dirt" ${edge.surface === 'dirt' ? 'selected' : ''}>Dirt / soil</option>
            </select>
          </div>
        </div>

        <div class="survey-grid-2">
          <div class="s-field">
            <label for="ee-slippery">Slippery when raining?</label>
            <select id="ee-slippery">
              <option value="" ${edge.slippery_when_wet === '' ? 'selected' : ''}>Not checked yet</option>
              <option value="no" ${edge.slippery_when_wet === 'no' ? 'selected' : ''}>No (good grip)</option>
              <option value="yes" ${edge.slippery_when_wet === 'yes' ? 'selected' : ''}>Yes (glossy tiles / moss / grate)</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ee-veh">Walk on vehicle road?</label>
            <select id="ee-veh">
              <option value="no" ${edge.shared_with_vehicles !== 'yes' ? 'selected' : ''}>No (dedicated walkway)</option>
              <option value="yes" ${edge.shared_with_vehicles === 'yes' ? 'selected' : ''}>Yes (shared with cars/bikes)</option>
            </select>
          </div>
        </div>

        <div class="survey-grid-3">
          <div class="s-field">
            <label for="ee-service">In service? (R6)</label>
            <select id="ee-service">
              <option value="yes" ${edge.in_service !== 'no' ? 'selected' : ''}>Yes (working)</option>
              <option value="no" ${edge.in_service === 'no' ? 'selected' : ''}>No (broken / closed)</option>
            </select>
          </div>
          <div class="s-field">
            <label for="ee-hours">Open hours (R6)</label>
            <input id="ee-hours" type="text" placeholder="07:30-22:00" value="${escapeHtml(edge.open_hours)}">
          </div>
          <div class="s-field">
            <label for="ee-blocked">Blocked now? (R5)</label>
            <select id="ee-blocked">
              <option value="no" ${edge.is_blocked !== 'yes' ? 'selected' : ''}>No (open)</option>
              <option value="yes" ${edge.is_blocked === 'yes' ? 'selected' : ''}>Yes (blocked)</option>
            </select>
          </div>
        </div>

        <div class="s-field">
          <label for="ee-notes">Field Notes (optional)</label>
          <textarea id="ee-notes" rows="2" placeholder="e.g. Narrow near drain grate, motorbikes often parked here, wind blows rain in…">${escapeHtml(edge.notes)}</textarea>
        </div>

        <div class="s-btn-row">
          <button type="button" class="s-btn s-btn-verify" id="btn-edge-verify-next">✓ Verify &amp; Next</button>
          <button type="button" class="s-btn s-btn-primary" id="btn-edge-save">Save</button>
          <button type="button" class="s-btn s-btn-danger" id="btn-edge-delete">Delete</button>
        </div>

        <div class="osm-waypoint-box" style="margin-top:10px;">
          <div class="osm-waypoint-header">
            <strong>Shape &amp; Length (${wps.length} bend${wps.length === 1 ? '' : 's'})</strong>
            <span class="stat-muted">Map: ${adm.polylineM}m</span>
          </div>
          <p class="s-help">Tap <strong>+</strong> on the map line to curve it, drag white dots to adjust, or double-click a dot to remove it.</p>
          <div class="s-btn-row" style="margin-top:6px;">
            <button type="button" class="s-btn s-btn-sm s-btn-outline" id="btn-edge-recalc">Use ${adm.polylineM}m</button>
            <button type="button" class="s-btn s-btn-sm s-btn-outline" id="btn-edge-split">✂ Split Path</button>
            <button type="button" class="s-btn s-btn-sm s-btn-outline" id="btn-edge-reverse">⇄ Reverse</button>
            ${
              wps.length
                ? '<button type="button" class="s-btn s-btn-sm s-btn-subtle" id="btn-edge-clear-wp">Straighten</button>'
                : ''
            }
          </div>
        </div>

        <details class="osm-advanced-details">
          <summary>More details (ID, endpoints, obstacles, OSM ref)</summary>
          <div class="survey-grid-2">
            <div class="s-field">
              <label for="ee-id">Path ID</label>
              <input id="ee-id" type="text" value="${escapeHtml(edge.edge_id)}">
            </div>
            <div class="s-field">
              <label for="ee-status">Check status</label>
              <select id="ee-status">
                <option value="unverified" ${edge.verification_status === 'unverified' ? 'selected' : ''}>unverified</option>
                <option value="verified" ${edge.verification_status === 'verified' ? 'selected' : ''}>verified</option>
                <option value="disputed" ${edge.verification_status === 'disputed' ? 'selected' : ''}>disputed</option>
              </select>
            </div>
          </div>
          <div class="survey-grid-2">
            <div class="s-field">
              <label for="ee-from">Start Point</label>
              <select id="ee-from">
                ${nodeOptions
                  .map(
                    o =>
                      `<option value="${escapeHtml(o.id)}" ${
                        edge.from_node === o.id ? 'selected' : ''
                      }>${escapeHtml(o.lbl)}</option>`
                  )
                  .join('')}
              </select>
            </div>
            <div class="s-field">
              <label for="ee-to">End Point</label>
              <select id="ee-to">
                ${nodeOptions
                  .map(
                    o =>
                      `<option value="${escapeHtml(o.id)}" ${
                        edge.to_node === o.id ? 'selected' : ''
                      }>${escapeHtml(o.lbl)}</option>`
                  )
                  .join('')}
              </select>
            </div>
          </div>
          <div class="s-field">
            <label for="ee-obstacles">Obstacles</label>
            <input id="ee-obstacles" type="text" placeholder="none or brief note" value="${escapeHtml(edge.obstacles)}">
          </div>
          <div class="survey-grid-3">
            <div class="s-field">
              <label for="ee-surveyor">Surveyor</label>
              <input id="ee-surveyor" type="text" maxlength="16" value="${escapeHtml(edge.surveyor || state.session.surveyor)}">
            </div>
            <div class="s-field">
              <label for="ee-date">Date</label>
              <input id="ee-date" type="date" value="${escapeHtml(edge.observed_date || state.session.observed_date)}">
            </div>
            <div class="s-field">
              <label for="ee-source">Source</label>
              <select id="ee-source">
                <option value="field_survey" ${edge.source === 'field_survey' ? 'selected' : ''}>field_survey</option>
                <option value="osm" ${edge.source === 'osm' ? 'selected' : ''}>osm</option>
              </select>
            </div>
          </div>
          <div class="s-field">
            <label for="ee-osm-ref">OSM Reference</label>
            <input id="ee-osm-ref" type="text" value="${escapeHtml(edge.osm_ref)}" placeholder="e.g. way/840414081">
          </div>
        </details>
      </section>
    `;

    host.querySelector('#btn-back-list')?.addEventListener('click', () => {
      selected = null;
      redrawAll();
      renderEditor();
    });

    host.querySelectorAll('[data-edge-preset]').forEach(btn => {
      btn.addEventListener('click', () => {
        const preset = EDGE_PRESETS[btn.dataset.edgePreset];
        if (!preset) return;
        pushUndo();
        for (const [k, v] of Object.entries(preset)) {
          if (k === 'label') continue;
          edge[k] = v;
        }
        edge.source = 'field_survey';
        saveState();
        redrawAll();
        renderEditor();
        showToast(`Applied "${preset.label}" preset to ${edge.edge_id}.`);
      });
    });

    host.querySelector('#btn-edge-recalc')?.addEventListener('click', () => {
      pushUndo();
      edge.distance_m = Math.max(0.5, adm.polylineM);
      saveState();
      redrawAll();
      renderEditor();
      showToast(`Set ${edge.edge_id} distance to ${edge.distance_m} m.`);
    });

    host.querySelector('#btn-edge-reverse')?.addEventListener('click', () => {
      pushUndo();
      reverseEdgeDirection(edge);
      saveState();
      redrawAll();
      renderEditor();
      showToast(`Reversed direction of ${edge.edge_id}.`);
    });

    host.querySelector('#btn-edge-split')?.addEventListener('click', () => {
      const pts = edgePolylinePoints(edge, nodeById);
      if (pts.length < 2) return;
      const midIdx = Math.floor((pts.length - 1) / 2);
      const midLat = (pts[midIdx][0] + pts[midIdx + 1][0]) / 2;
      const midLon = (pts[midIdx][1] + pts[midIdx + 1][1]) / 2;
      pushUndo();
      const res = splitEdgeAtPoint(state, edge.edge_id, midLat, midLon);
      if (res) {
        selected = { type: 'node', id: res.node.node_id };
        saveState();
        redrawAll();
        renderEditor();
        showToast(`Split ${edge.edge_id} at midpoint node ${res.node.node_id}.`);
      }
    });

    host.querySelector('#btn-edge-clear-wp')?.addEventListener('click', () => {
      pushUndo();
      edge.waypoints = [];
      edge.distance_m = Math.max(0.5, polylineLengthMeters(edgePolylinePoints(edge, nodeById)));
      saveState();
      redrawAll();
      renderEditor();
      showToast(`Cleared curved waypoints on ${edge.edge_id}.`);
    });

    function commitEdgeForm({ forceVerified = false, jumpNext = false } = {}) {
      const nextId = host.querySelector('#ee-id').value.trim();
      const nextFrom = host.querySelector('#ee-from').value;
      const nextTo = host.querySelector('#ee-to').value;
      const nextDist = Number(host.querySelector('#ee-dist').value);
      if (!nextId) {
        showToast('Path ID cannot be empty.');
        return;
      }
      if (nextId !== edge.edge_id && state.edges.some(e => e.edge_id === nextId)) {
        showToast(`Path ID "${nextId}" already exists.`);
        return;
      }
      if (nextFrom === nextTo) {
        showToast('Start Point and End Point must be different.');
        return;
      }
      if (!Number.isFinite(nextDist) || nextDist <= 0) {
        showToast('Length must be a positive number.');
        return;
      }

      pushUndo();
      edge.edge_id = nextId;
      edge.from_node = nextFrom;
      edge.to_node = nextTo;
      edge.edge_type = host.querySelector('#ee-type').value;
      edge.distance_m = Math.round(nextDist * 10) / 10;
      edge.slope_deg = host.querySelector('#ee-slope').value.trim();
      edge.width_m = host.querySelector('#ee-width').value.trim();
      edge.stairs = host.querySelector('#ee-stairs').value;
      edge.stair_count = host.querySelector('#ee-steps').value.trim();
      edge.ramp = host.querySelector('#ee-ramp').value;
      edge.surface = host.querySelector('#ee-surface').value;
      edge.kerb = host.querySelector('#ee-kerb').value;
      edge.covered = host.querySelector('#ee-covered').value;
      edge.slippery_when_wet = host.querySelector('#ee-slippery').value;
      edge.shared_with_vehicles = host.querySelector('#ee-veh').value;
      edge.open_hours = host.querySelector('#ee-hours').value.trim();
      edge.in_service = host.querySelector('#ee-service').value;
      edge.is_blocked = host.querySelector('#ee-blocked').value;
      edge.obstacles = host.querySelector('#ee-obstacles').value.trim();
      edge.verification_status = forceVerified ? 'verified' : host.querySelector('#ee-status').value;
      edge.surveyor = host.querySelector('#ee-surveyor').value.trim() || state.session.surveyor;
      edge.observed_date = host.querySelector('#ee-date').value || state.session.observed_date;
      edge.source = forceVerified ? 'field_survey' : host.querySelector('#ee-source').value;
      edge.osm_ref = host.querySelector('#ee-osm-ref').value.trim();
      edge.notes = host.querySelector('#ee-notes').value.trim();

      const savedId = edge.edge_id;
      selected = { type: 'edge', id: savedId };
      saveState();
      redrawAll();

      if (jumpNext) {
        const pts = edgePolylinePoints(edge, new Map(state.nodes.map(n => [n.node_id, n])));
        const mid = pts.length ? pts[Math.floor(pts.length / 2)] : [1.563941, 103.638064];
        const nxt = findNearestUnverifiedEdge(state, mid[0], mid[1], savedId);
        if (nxt) {
          focusEdge(nxt.edge_id);
          showToast(`Verified ${savedId} ✓ → opened next path ${nxt.edge_id}`);
          return;
        }
        renderEditor();
        showToast(`Verified ${savedId} ✓ — all paths on this map are now checked!`);
        return;
      }

      renderEditor();
      showToast(forceVerified ? `Verified path ${savedId}.` : `Saved path ${savedId}.`);
    }

    host.querySelector('#btn-edge-save')?.addEventListener('click', () => commitEdgeForm());
    host.querySelector('#btn-edge-verify-next')?.addEventListener('click', () =>
      commitEdgeForm({ forceVerified: true, jumpNext: true })
    );
    host.querySelector('#btn-edge-delete')?.addEventListener('click', () => {
      const deletedId = edge.edge_id;
      pushUndo();
      state.edges = state.edges.filter(e => e.edge_id !== deletedId);
      selected = null;
      saveState();
      redrawAll();
      renderEditor();
      showToast(`Deleted edge ${deletedId}. Press Undo to restore.`);
    });
  }

  function renderBuildingMetaEditor() {
    const host = document.getElementById('osm-building-meta-host');
    if (!host) return;
    const ids = Object.keys(state.buildings || {});
    host.innerHTML = ids
      .map(bId => {
        const b = state.buildings[bId];
        return `
          <div style="border-top:1px solid var(--line);padding-top:8px;margin-top:8px;" data-bldg-box="${escapeHtml(bId)}">
            <strong style="display:block;font-size:12.5px;margin-bottom:6px;color:var(--brand);">${escapeHtml(
              bId
            )} · ${escapeHtml(b.name || bId)}</strong>
            <div class="survey-grid-2">
              <div class="s-field">
                <label>Entrances (; separated)</label>
                <input type="text" data-bfield="entrance_node_ids" value="${escapeHtml(
                  b.entrance_node_ids
                )}">
              </div>
              <div class="s-field">
                <label>Step-free entrances</label>
                <input type="text" data-bfield="step_free_entrance_ids" value="${escapeHtml(
                  b.step_free_entrance_ids
                )}">
              </div>
            </div>
            <div class="survey-grid-3">
              <div class="s-field">
                <label>Lift</label>
                <select data-bfield="lift_available">
                  <option value="unknown" ${b.lift_available === 'unknown' ? 'selected' : ''}>unknown</option>
                  <option value="yes" ${b.lift_available === 'yes' ? 'selected' : ''}>yes</option>
                  <option value="no" ${b.lift_available === 'no' ? 'selected' : ''}>no</option>
                </select>
              </div>
              <div class="s-field">
                <label>Lift open</label>
                <input type="text" placeholder="07:30" data-bfield="lift_open" value="${escapeHtml(
                  b.lift_open
                )}">
              </div>
              <div class="s-field">
                <label>Lift close</label>
                <input type="text" placeholder="22:00" data-bfield="lift_close" value="${escapeHtml(
                  b.lift_close
                )}">
              </div>
            </div>
            <div class="survey-grid-2">
              <div class="s-field">
                <label>Accessible toilet</label>
                <select data-bfield="accessible_toilet">
                  <option value="unknown" ${b.accessible_toilet === 'unknown' ? 'selected' : ''}>unknown</option>
                  <option value="yes" ${b.accessible_toilet === 'yes' ? 'selected' : ''}>yes</option>
                  <option value="no" ${b.accessible_toilet === 'no' ? 'selected' : ''}>no</option>
                </select>
              </div>
              <div class="s-field">
                <label>Verification</label>
                <select data-bfield="verification_status">
                  <option value="unverified" ${b.verification_status === 'unverified' ? 'selected' : ''}>unverified</option>
                  <option value="verified" ${b.verification_status === 'verified' ? 'selected' : ''}>verified</option>
                  <option value="disputed" ${b.verification_status === 'disputed' ? 'selected' : ''}>disputed</option>
                </select>
              </div>
            </div>
            <div class="s-field">
              <label>Ramp locations</label>
              <input type="text" placeholder="e.g. Side foyer ramp near parking" data-bfield="ramp_locations" value="${escapeHtml(
                b.ramp_locations
              )}">
            </div>
          </div>`;
      })
      .join('');

    host.querySelectorAll('[data-bldg-box]').forEach(box => {
      const bId = box.dataset.bldgBox;
      box.querySelectorAll('[data-bfield]').forEach(inp => {
        inp.addEventListener('change', () => {
          state.buildings[bId][inp.dataset.bfield] = inp.value.trim();
          saveState();
        });
      });
    });
  }

  async function loadBundledOsmStarter({ announce = true } = {}) {
    try {
      let data = null;
      if (typeof window !== 'undefined' && window.__UTM_OSM_STARTER__) {
        data = window.__UTM_OSM_STARTER__;
      } else {
        const res = await fetch('/api/osm-survey/starter');
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        data = await res.json();
      }
      const fresh = createPortalsOnlyState(state.session.observed_date);
      state.buildings = JSON.parse(JSON.stringify(data.buildings || fresh.buildings));
      state.footprints = JSON.parse(JSON.stringify(data.footprints || []));
      state.nodes = (data.nodes || []).map(n => sanitizeNodeRecord(n, state.session.observed_date));
      state.edges = (data.edges || []).map(e => sanitizeEdgeRecord(e, state.session.observed_date));
      selected = null;
      pendingFromNodeId = null;
      saveState();
      redrawAll();
      renderEditor();
      renderBuildingMetaEditor();
      fitAllNodes();
      if (announce) {
        showToast(
          `Loaded UTM OpenStreetMap starter (${state.nodes.length} points, ${state.edges.length} paths).`
        );
      }
    } catch (err) {
      if (announce) showToast(`Could not load UTM OSM starter: ${err.message}`);
    }
  }

  async function fetchLiveOsmInView() {
    if (!map) return;
    const btn = document.getElementById('btn-fetch-osm');
    const bounds = map.getBounds();
    const includeRoads = Boolean(document.getElementById('chk-include-roads')?.checked);
    const s = bounds.getSouth();
    const w = bounds.getWest();
    const n = bounds.getNorth();
    const e = bounds.getEast();
    if (n - s > 0.015 || e - w > 0.015) {
      showToast('Zoom in closer before fetching live OSM (under ~1.5 km wide).');
      return;
    }
    if (btn) {
      btn.disabled = true;
      btn.textContent = 'Fetching OSM…';
    }
    try {
      let data = null;
      if (typeof window !== 'undefined' && window.__UTM_PORTABLE_MODE__) {
        const q = `[out:json][timeout:18];(way["highway"](${s.toFixed(6)},${w.toFixed(6)},${n.toFixed(6)},${e.toFixed(6)});way["building"](${s.toFixed(6)},${w.toFixed(6)},${n.toFixed(6)},${e.toFixed(6)}););(._;>;);out body;`;
        const res = await fetch('https://overpass-api.de/api/interpreter', {
          method: 'POST',
          headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
          body: new URLSearchParams({ data: q }).toString(),
        });
        if (!res.ok) throw new Error(`Overpass HTTP ${res.status}`);
        data = convertOverpassJsonInBrowser(await res.json(), state.session.observed_date, includeRoads);
      } else {
        const res = await fetch('/api/osm-survey/fetch', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ south: s, west: w, north: n, east: e, include_roads: includeRoads }),
        });
        data = await res.json();
        if (!res.ok) throw new Error(data.message || `HTTP ${res.status}`);
      }
      pushUndo();
      const merged = mergeGraphPayload(state, data, { preserveExisting: true });
      saveState();
      redrawAll();
      renderEditor();
      showToast(
        `Fetched live OSM: +${merged.addedNodes} new points, +${merged.addedEdges} new paths.`
      );
    } catch (err) {
      showToast(`Live OSM fetch failed: ${err.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.textContent = 'Fetch live OSM in view';
      }
    }
  }

  async function loadLocalDbGraph() {
    const btn = document.getElementById('btn-load-db');
    if (btn) btn.disabled = true;
    try {
      const res = await fetch('/api/osm-survey/db-graph');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (!Array.isArray(data.nodes) || !data.nodes.length) {
        showToast('Local SQLite database currently has no nodes.');
        return;
      }
      pushUndo();
      state.buildings = data.buildings || state.buildings;
      state.nodes = data.nodes.map(n => sanitizeNodeRecord(n, state.session.observed_date));
      state.edges = (data.edges || []).map(e => sanitizeEdgeRecord(e, state.session.observed_date));
      if (Array.isArray(data.footprints) && data.footprints.length) {
        state.footprints = data.footprints;
      }
      selected = null;
      saveState();
      redrawAll();
      renderEditor();
      renderBuildingMetaEditor();
      fitAllNodes();
      showToast(`Loaded ${state.nodes.length} nodes & ${state.edges.length} edges from local SQLite DB.`);
    } catch (err) {
      showToast(`Failed to load DB graph: ${err.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  // Initialize Leaflet OSM Map
  if (!window.L) {
    mapEl.innerHTML =
      '<div style="padding:24px;color:var(--ink);"><strong>Map library unavailable.</strong> Check internet access to load OpenStreetMap tiles. You can still browse, edit, and export nodes &amp; edges from the sidebar.</div>';
  } else {
    map = L.map(mapEl, { zoomControl: false, scrollWheelZoom: true, maxZoom: 20 }).setView(
      [1.5637, 103.6383],
      17
    );

    tileLayers = {
      osm: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 20,
        maxNativeZoom: 19,
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors',
      }),
      satellite: L.tileLayer(
        'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
        {
          maxZoom: 20,
          maxNativeZoom: 19,
          attribution: 'Tiles &copy; Esri, Maxar, Earthstar Geographics',
        }
      ),
      light: L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
        maxZoom: 20,
        maxNativeZoom: 19,
        attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
      }),
    };

    applyBasemap('osm');
    footprintLayer = L.layerGroup().addTo(map);
    edgeLayer = L.layerGroup().addTo(map);
    vertexLayer = L.layerGroup().addTo(map);
    nodeLayer = L.layerGroup().addTo(map);

    map.on('mousemove', ev => {
      const coordEl = document.getElementById('osm-canvas-coords');
      if (coordEl) {
        coordEl.textContent = `Cursor: ${ev.latlng.lat.toFixed(6)}, ${ev.latlng.lng.toFixed(6)} · Zoom ${map.getZoom()}`;
      }
    });

    map.on('click', ev => {
      if (mode === 'add-node') {
        const meta = ROLE_META[addRole] || ROLE_META.junction;
        pushUndo();
        const existingIds = new Set(state.nodes.map(n => n.node_id));
        const nid = nextSequentialId(meta.prefix, existingIds, 2);
        const newNode = sanitizeNodeRecord({
          node_id: nid,
          name: meta.defaultSelectable ? `${meta.label} ${nid}` : nid,
          node_type: meta.nodeType,
          role: addRole,
          selectable: meta.defaultSelectable,
          building_id: '',
          level: 0,
          lat: roundCoord(ev.latlng.lat),
          lon: roundCoord(ev.latlng.lng),
          source: 'field_survey',
          osm_ref: '',
          observed_date: state.session.observed_date,
          verification_status: state.session.verification_status,
          notes: '',
        });
        state.nodes.push(newNode);
        selected = { type: 'node', id: nid };
        saveState();
        redrawAll();
        renderEditor();
        showToast(`Placed ${meta.label} ${nid}.`);
        return;
      }
      if (mode === 'select' && selected) {
        selected = null;
        redrawAll();
        renderEditor();
      }
    });

    new ResizeObserver(() => map.invalidateSize()).observe(mapEl);
  }

  // Bind UI controls
  document.querySelectorAll('.osm-modes .survey-mode-btn').forEach(btn => {
    btn.addEventListener('click', () => setMode(btn.dataset.mode));
  });
  document.querySelectorAll('#osm-role-bar .role-chip').forEach(btn => {
    btn.addEventListener('click', () => setAddRole(btn.dataset.role));
  });
  document.querySelectorAll('.osm-zone-chip').forEach(btn => {
    btn.addEventListener('click', () => jumpToZone(btn.dataset.zone));
  });
  document.getElementById('btn-undo')?.addEventListener('click', undo);
  document.getElementById('btn-redo')?.addEventListener('click', redo);
  document.getElementById('btn-next-unverified')?.addEventListener('click', () =>
    jumpToNextUnverified(selected?.type === 'edge' ? selected.id : null)
  );
  document.getElementById('btn-copy-summary')?.addEventListener('click', async () => {
    const summary = buildWhatsAppProgressSummary(state);
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(summary);
        showToast('Copied WhatsApp update to clipboard! Paste it in your group chat.');
      } else {
        window.prompt('Copy this update for WhatsApp:', summary);
      }
    } catch {
      window.prompt('Copy this update for WhatsApp:', summary);
    }
  });

  // Remember Quick Start open/closed preference
  const qsEl = document.getElementById('osm-quickstart');
  if (qsEl) {
    try {
      if (localStorage.getItem(QUICKSTART_KEY) === '1') qsEl.removeAttribute('open');
      qsEl.addEventListener('toggle', () => {
        localStorage.setItem(QUICKSTART_KEY, qsEl.open ? '0' : '1');
      });
    } catch {
      // Ignore storage errors
    }
  }

  // Hide Flask-only controls when opened as a standalone portable HTML file
  if (typeof window !== 'undefined' && window.__UTM_PORTABLE_MODE__) {
    ['btn-load-db', 'btn-download-portable', 'link-indoor-survey'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    });
  }
  document.getElementById('btn-osm-cancel-connect')?.addEventListener('click', () => {
    pendingFromNodeId = null;
    if (mode === 'split-edge') setMode('select');
    else {
      updateConnectBanner();
      redrawAll();
    }
  });

  document.querySelectorAll('.osm-top-controls [data-basemap]').forEach(btn => {
    btn.addEventListener('click', () => applyBasemap(btn.dataset.basemap));
  });
  document.getElementById('osm-color-mode')?.addEventListener('change', ev => {
    colorMode = ev.target.value;
    redrawAll();
  });

  document.getElementById('btn-osm-zoom-in')?.addEventListener('click', () => map?.zoomIn());
  document.getElementById('btn-osm-zoom-out')?.addEventListener('click', () => map?.zoomOut());
  document.getElementById('btn-osm-fit')?.addEventListener('click', fitAllNodes);

  document.getElementById('btn-osm-labels')?.addEventListener('click', ev => {
    showLabels = !showLabels;
    ev.currentTarget.setAttribute('aria-pressed', String(showLabels));
    redrawAll();
  });
  document.getElementById('btn-osm-footprints')?.addEventListener('click', ev => {
    showFootprints = !showFootprints;
    ev.currentTarget.setAttribute('aria-pressed', String(showFootprints));
    redrawFootprints();
  });

  // Foreground click-only GPS locate (never stored or sent to server)
  function clearGpsPin() {
    if (map && gpsMarker) map.removeLayer(gpsMarker);
    if (map && gpsCircle) map.removeLayer(gpsCircle);
    gpsMarker = null;
    gpsCircle = null;
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) clearGpsPin();
  });
  document.getElementById('btn-osm-locate')?.addEventListener('click', () => {
    if (!map) return;
    if (!navigator.geolocation) {
      showToast('Browser geolocation is unavailable.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      pos => {
        const pt = [pos.coords.latitude, pos.coords.longitude];
        if (!gpsMarker) {
          gpsMarker = L.circleMarker(pt, {
            radius: 7,
            color: '#ffffff',
            weight: 3,
            fillColor: '#2563eb',
            fillOpacity: 1,
          })
            .bindPopup('Current device location (foreground only, not stored).')
            .addTo(map);
          gpsCircle = L.circle(pt, {
            radius: pos.coords.accuracy || 15,
            color: '#2563eb',
            weight: 1,
            fillOpacity: 0.08,
          }).addTo(map);
        } else {
          gpsMarker.setLatLng(pt);
          gpsCircle.setLatLng(pt).setRadius(pos.coords.accuracy || 15);
        }
        map.setView(pt, Math.max(map.getZoom(), 18));
        showToast(`Located (±${Math.round(pos.coords.accuracy || 0)} m).`);
      },
      err => showToast(`GPS error: ${err.message}`),
      { enableHighAccuracy: true, timeout: 10000 }
    );
  });

  // Data sources
  document.getElementById('btn-fetch-osm')?.addEventListener('click', fetchLiveOsmInView);
  document.getElementById('btn-load-db')?.addEventListener('click', loadLocalDbGraph);
  document.getElementById('btn-reset-osm')?.addEventListener('click', () => {
    if (!window.confirm('Replace current draft with the bundled UTM OpenStreetMap starter graph?')) {
      return;
    }
    pushUndo();
    loadBundledOsmStarter({ announce: true });
  });
  document.getElementById('btn-reset-portals')?.addEventListener('click', () => {
    if (!window.confirm('Clear OSM walkways and keep only the 8 campus building portals/junctions?')) {
      return;
    }
    pushUndo();
    const fresh = createPortalsOnlyState(state.session.observed_date);
    state.buildings = fresh.buildings;
    state.nodes = fresh.nodes;
    state.edges = [];
    selected = null;
    saveState();
    redrawAll();
    renderEditor();
    renderBuildingMetaEditor();
    fitAllNodes();
    showToast('Reset to clean 8-portal starter.');
  });

  // Session defaults
  const survInp = document.getElementById('osm-session-surveyor');
  const dateInp = document.getElementById('osm-session-date');
  const verInp = document.getElementById('osm-session-verified');
  if (survInp) {
    survInp.value = state.session.surveyor || 'S1';
    const onSurveyorChange = () => {
      state.session.surveyor = survInp.value.trim() || 'S1';
      saveState();
      showToast(`Active surveyor set to ${state.session.surveyor}.`);
    };
    survInp.addEventListener('change', onSurveyorChange);
    if (survInp.tagName === 'INPUT') survInp.addEventListener('input', onSurveyorChange);
  }
  if (dateInp) {
    dateInp.value = state.session.observed_date || new Date().toISOString().slice(0, 10);
    dateInp.addEventListener('change', () => {
      state.session.observed_date = dateInp.value;
      saveState();
    });
  }
  if (verInp) {
    verInp.value = state.session.verification_status || 'unverified';
    verInp.addEventListener('change', () => {
      state.session.verification_status = verInp.value;
      saveState();
    });
  }

  // Export & Import actions
  document.getElementById('btn-osm-export-csv')?.addEventListener('click', () => {
    const bundle = buildUnifiedCsvBundle(state);
    downloadText('buildings.csv', bundle.buildingsCsv, 'text/csv;charset=utf-8');
    setTimeout(() => downloadText('nodes.csv', bundle.nodesCsv, 'text/csv;charset=utf-8'), 220);
    setTimeout(() => downloadText('edges.csv', bundle.edgesCsv, 'text/csv;charset=utf-8'), 440);
    showToast('Exported buildings.csv, nodes.csv & edges.csv (Unified CSV v1.0).');
  });

  document.getElementById('btn-osm-export-geojson')?.addEventListener('click', () => {
    const fc = buildGeoJsonFeatureCollection(state);
    downloadText(
      `utm_osm_survey_${state.session.observed_date || 'draft'}.geojson`,
      JSON.stringify(fc, null, 2),
      'application/geo+json;charset=utf-8'
    );
    showToast(`Exported GeoJSON (${fc.features.length} features).`);
  });

  document.getElementById('btn-osm-export-json')?.addEventListener('click', () => {
    downloadText(
      `utm_osm_survey_${state.session.surveyor || 'S1'}_${state.session.observed_date || 'draft'}.json`,
      JSON.stringify(state, null, 2),
      'application/json;charset=utf-8'
    );
    showToast('Saved JSON survey draft.');
  });

  const fileJson = document.getElementById('file-osm-import-json');
  document.getElementById('btn-osm-import-json')?.addEventListener('click', () => fileJson?.click());
  fileJson?.addEventListener('change', async () => {
    const f = fileJson.files?.[0];
    if (!f) return;
    try {
      const parsed = JSON.parse(await f.text());
      if (!Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) {
        throw new Error('JSON must contain nodes and edges arrays.');
      }
      const mergeMode = window.confirm(
        'Click OK to MERGE your teammate\'s edits (adds new paths and upgrades unverified OSM paths with their verified checks), or Cancel to REPLACE everything.'
      );
      pushUndo();
      if (!mergeMode) {
        state.nodes = [];
        state.edges = [];
      }
      const res = mergeGraphPayload(state, parsed, {
        preserveExisting: mergeMode,
        preferVerified: mergeMode,
      });
      selected = null;
      saveState();
      redrawAll();
      renderEditor();
      renderBuildingMetaEditor();
      fitAllNodes();
      showToast(
        `Merged teammate file: +${res.addedNodes} new / ${res.updatedNodes} verified points, +${res.addedEdges} new / ${res.updatedEdges} verified paths.`
      );
    } catch (err) {
      showToast(`JSON import failed: ${err.message}`);
    } finally {
      fileJson.value = '';
    }
  });

  const fileCsv = document.getElementById('file-osm-import-csv');
  document.getElementById('btn-osm-import-csv')?.addEventListener('click', () => fileCsv?.click());
  fileCsv?.addEventListener('change', async () => {
    const files = Array.from(fileCsv.files || []);
    if (!files.length) return;
    try {
      let nodesCsv = '';
      let edgesCsv = '';
      let buildingsCsv = '';
      for (const f of files) {
        const text = await f.text();
        const headerLine = (text.split(/\r?\n/)[0] || '').toLowerCase();
        if (headerLine.includes('from_node') && headerLine.includes('to_node')) edgesCsv = text;
        else if (headerLine.includes('building_id') && headerLine.includes('lift_available'))
          buildingsCsv = text;
        else if (headerLine.includes('node_id') && headerLine.includes('lat')) nodesCsv = text;
      }
      if (!nodesCsv && !edgesCsv && !buildingsCsv) {
        throw new Error('Unrecognized CSV headers. Select nodes.csv, edges.csv, and/or buildings.csv.');
      }
      pushUndo();
      const res = importCsvFilesIntoState(state, { nodesCsv, edgesCsv, buildingsCsv });
      selected = null;
      saveState();
      redrawAll();
      renderEditor();
      renderBuildingMetaEditor();
      fitAllNodes();
      showToast(
        `Imported CSV(s): +${res.addedNodes}N/${res.updatedNodes}upd, +${res.addedEdges}E/${res.updatedEdges}upd.`
      );
    } catch (err) {
      showToast(`CSV import failed: ${err.message}`);
    } finally {
      fileCsv.value = '';
    }
  });

  // Mobile collapsible sheet
  const sheetToggle = document.getElementById('osm-sheet-toggle');
  const aside = document.getElementById('osm-survey-aside');
  sheetToggle?.addEventListener('click', () => {
    const expanded = sheetToggle.getAttribute('aria-expanded') === 'true';
    sheetToggle.setAttribute('aria-expanded', String(!expanded));
    aside?.classList.toggle('is-collapsed', expanded);
    setTimeout(() => map?.invalidateSize(), 200);
  });

  // Keyboard shortcuts
  document.addEventListener('keydown', ev => {
    const tag = document.activeElement?.tagName;
    const isTyping = tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';

    if ((ev.ctrlKey || ev.metaKey) && !isTyping) {
      if (ev.key.toLowerCase() === 'z' && !ev.shiftKey) {
        ev.preventDefault();
        undo();
        return;
      }
      if (ev.key.toLowerCase() === 'y' || (ev.key.toLowerCase() === 'z' && ev.shiftKey)) {
        ev.preventDefault();
        redo();
        return;
      }
    }
    if (isTyping) return;
    if (ev.key === '1') setMode('select');
    else if (ev.key === '2') setMode('add-node');
    else if (ev.key === '3') setMode('add-edge');
    else if (ev.key === '4') setMode('split-edge');
    else if (ev.key === 'Escape') {
      if (pendingFromNodeId) {
        pendingFromNodeId = null;
        updateConnectBanner();
        redrawAll();
      } else if (mode !== 'select') {
        setMode('select');
      } else if (selected) {
        selected = null;
        redrawAll();
        renderEditor();
      }
    }
  });

  // Initial render & starter auto-load
  updateHistoryButtons();
  renderBuildingMetaEditor();
  if (loadedFromStorage) {
    redrawAll();
    renderEditor();
    fitAllNodes();
  } else {
    redrawAll();
    renderEditor();
    loadBundledOsmStarter({ announce: false });
  }
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initBrowserApp);
  } else {
    initBrowserApp();
  }
}
