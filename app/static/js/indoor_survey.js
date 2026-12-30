// Dedicated 2D Indoor Node & Edge Field Survey Builder (/indoor-survey)
// Designed for N28 & N28A (Aras 1 - Aras 5) L.CRS.Simple floorplans.
// Produces buildings.csv, nodes.csv, and edges.csv 100% compatible with:
//   python scripts/init_database.py --csv-dir <dir>
// including indoor_x, indoor_y, kerb, edge_type, open_hours, in_service,
// and 2-anchor similarity-calibrated WGS84 (lat, lon) so A* Haversine heuristics
// and validate_edge_distance() remain strictly admissible across multi-portal buildings.

export const STORAGE_KEY = 'utm_iars_indoor_survey_v1';
const WHEELCHAIR_MIN_WIDTH_M = 0.815;
const WHEELCHAIR_MAX_SLOPE_DEG = 8.0;
const ADMISSIBILITY_TOLERANCE_M = 0.5;

export const FALLBACK_BUILDINGS = [
  {
    building_id: 'N28',
    name: 'N28',
    title: 'Block N28 · Faculty of Computing',
    default_level: 1,
    reference_position: [1.563941, 103.638064],
    image_width: 1344,
    image_height: 756,
    anchors: [
      { node_id: 'N28_ENT', level: 1, indoor_x: 1015.0, indoor_y: 355.0, lat: 1.563941, lon: 103.638064 },
      { node_id: 'N28_BRIDGE', level: 1, indoor_x: 480.0, indoor_y: 352.0, lat: 1.564330, lon: 103.637878 },
    ],
    floors: [1, 2, 3, 4, 5].map(lvl => ({
      level: lvl,
      label: `Aras ${lvl}`,
      short_label: `L${lvl}`,
      image_url: `/static/img/floorplans/n28_aras${lvl}.png`,
      width: 1344,
      height: 756,
    })),
  },
  {
    building_id: 'N28A',
    name: 'N28A',
    title: 'Block N28A · Faculty of Computing',
    default_level: 1,
    reference_position: [1.564727, 103.637297],
    image_width: 1152,
    image_height: 864,
    anchors: [
      { node_id: 'N28A_ENT', level: 1, indoor_x: 758.0, indoor_y: 362.0, lat: 1.564727, lon: 103.637297 },
      { node_id: 'N28A_L2', level: 2, indoor_x: 962.0, indoor_y: 252.0, lat: 1.564685, lon: 103.637470 },
    ],
    floors: [1, 2, 3, 4, 5].map(lvl => ({
      level: lvl,
      label: `Aras ${lvl}`,
      short_label: `L${lvl}`,
      image_url: `/static/img/floorplans/n28a_aras${lvl}.png`,
      width: 1152,
      height: 864,
    })),
  },
];

const ROLE_META = {
  room: { label: 'Room / Facility', prefix: 'ROOM', defaultSelectable: true },
  junction: { label: 'Corridor Turn', prefix: 'CORR', defaultSelectable: false },
  lift: { label: 'Lift Landing', prefix: 'LIFT', defaultSelectable: false },
  stairs: { label: 'Stair Landing', prefix: 'STAIRS', defaultSelectable: false },
  ramp: { label: 'Ramp Landing', prefix: 'RAMP', defaultSelectable: false },
  entrance: { label: 'Entrance / Portal', prefix: 'ENT', defaultSelectable: true },
};

const EDGE_PRESETS = {
  corridor: {
    label: 'Flat Corridor',
    edge_type: 'corridor',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    slope_deg: '0',
    surface: 'tiles',
    kerb: 'none',
    covered: 'yes',
    slippery_when_wet: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  lift: {
    label: 'Passenger Lift',
    edge_type: 'lift',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    slope_deg: '0',
    surface: 'tiles',
    kerb: 'none',
    covered: 'yes',
    slippery_when_wet: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  stairs: {
    label: 'Indoor Stairs',
    edge_type: 'stairs',
    stairs: 'yes',
    stair_count: '20',
    ramp: 'no',
    slope_deg: '0',
    surface: 'tiles',
    kerb: 'none',
    covered: 'yes',
    slippery_when_wet: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  ramp: {
    label: 'Indoor Ramp',
    edge_type: 'ramp',
    stairs: 'no',
    stair_count: '',
    ramp: 'yes',
    slope_deg: '',
    surface: 'smooth_paved',
    kerb: 'cut',
    covered: 'yes',
    slippery_when_wet: 'no',
    in_service: 'yes',
    is_blocked: 'no',
  },
  bridge: {
    label: 'Connecting Bridge',
    edge_type: 'bridge',
    stairs: 'no',
    stair_count: '',
    ramp: 'no',
    slope_deg: '0',
    surface: 'smooth_paved',
    kerb: 'none',
    covered: 'partial',
    slippery_when_wet: 'unknown',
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

function getBuildingMeta(buildingId, catalogList = FALLBACK_BUILDINGS) {
  const norm = String(buildingId || '').trim().toUpperCase();
  return (
    catalogList.find(b => b.building_id === norm) ||
    FALLBACK_BUILDINGS.find(b => b.building_id === norm) ||
    FALLBACK_BUILDINGS[0]
  );
}

/**
 * 2-anchor 2D similarity transform mapping floorplan pixel (indoor_x, indoor_y)
 * to admissible WGS84 (lat, lon) inside the building's OSM footprint.
 */
export function projectIndoorToWgs84(buildingId, indoorX, indoorY, catalogList = FALLBACK_BUILDINGS) {
  const meta = getBuildingMeta(buildingId, catalogList);
  const anchors = meta.anchors || FALLBACK_BUILDINGS.find(b => b.building_id === meta.building_id)?.anchors || [];
  if (anchors.length < 2) {
    const [lat, lon] = meta.reference_position || [1.563941, 103.638064];
    return { lat, lon, scaleMPerPx: 0.09 };
  }

  const [p1, p2] = anchors;
  const metersPerDegLat = (Math.PI / 180) * 6371000;
  const metersPerDegLon = metersPerDegLat * Math.cos((p1.lat * Math.PI) / 180);

  const u2 = p2.indoor_x - p1.indoor_x;
  const v2 = -(p2.indoor_y - p1.indoor_y);
  const denom = u2 * u2 + v2 * v2;
  if (denom < 1e-6) {
    return { lat: p1.lat, lon: p1.lon, scaleMPerPx: 0.09 };
  }

  const east2 = (p2.lon - p1.lon) * metersPerDegLon;
  const north2 = (p2.lat - p1.lat) * metersPerDegLat;
  const a = (east2 * u2 + north2 * v2) / denom;
  const b = (north2 * u2 - east2 * v2) / denom;

  const u = Number(indoorX) - p1.indoor_x;
  const v = -(Number(indoorY) - p1.indoor_y);
  const east = a * u - b * v;
  const north = b * u + a * v;

  const lat = Math.round((p1.lat + north / metersPerDegLat) * 1e6) / 1e6;
  const lon = Math.round((p1.lon + east / metersPerDegLon) * 1e6) / 1e6;
  const scaleMPerPx = Math.hypot(a, b);
  return { lat, lon, scaleMPerPx };
}

export function buildingScaleMPerPx(buildingId, catalogList = FALLBACK_BUILDINGS) {
  return projectIndoorToWgs84(buildingId, 0, 0, catalogList).scaleMPerPx;
}

export function estimateEdgeDistanceM(nodeA, nodeB, edgeType = 'corridor', catalogList = FALLBACK_BUILDINGS) {
  if (!nodeA || !nodeB) return 5.0;
  const straightWgs = haversineMeters(Number(nodeA.lat), Number(nodeA.lon), Number(nodeB.lat), Number(nodeB.lon));
  const sameBuilding = nodeA.building_id && nodeA.building_id === nodeB.building_id;
  const floorDiff = Math.abs(Number(nodeA.level || 1) - Number(nodeB.level || 1));

  if (sameBuilding && floorDiff > 0) {
    const perFloor = edgeType === 'lift' ? 4.0 : edgeType === 'stairs' ? 7.5 : 10.0;
    const horizPx = Math.hypot(
      Number(nodeA.indoor_x || 0) - Number(nodeB.indoor_x || 0),
      Number(nodeA.indoor_y || 0) - Number(nodeB.indoor_y || 0)
    );
    const horizM = horizPx * buildingScaleMPerPx(nodeA.building_id, catalogList);
    return Math.round(Math.max(straightWgs + 0.2, floorDiff * perFloor + horizM) * 10) / 10;
  }

  let est = straightWgs * 1.06;
  if (sameBuilding && nodeA.indoor_x != null && nodeB.indoor_x != null) {
    const px = Math.hypot(
      Number(nodeA.indoor_x) - Number(nodeB.indoor_x),
      Number(nodeA.indoor_y) - Number(nodeB.indoor_y)
    );
    const pxM = px * buildingScaleMPerPx(nodeA.building_id, catalogList) * 1.06;
    est = Math.max(est, pxM);
  }
  return Math.round(Math.max(1.0, straightWgs + 0.1, est) * 10) / 10;
}

export function createStarterState(today = new Date().toISOString().slice(0, 10)) {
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
        lift_available: 'yes',
        lift_open: '07:30',
        lift_close: '22:00',
        lift_days: 'daily',
        accessible_toilet: 'unknown',
        ramp_locations: '',
        facilities: '',
        notes: 'Verify lift hours and step-free entrances on site',
      },
      N28A: {
        building_id: 'N28A',
        name: 'Block N28A (Faculty of Computing)',
        description: 'Faculty of Computing laboratories and lecture rooms',
        lift_available: 'yes',
        lift_open: '07:30',
        lift_close: '22:00',
        lift_days: 'daily',
        accessible_toilet: 'unknown',
        ramp_locations: '',
        facilities: '',
        notes: 'Verify lift working status and operating hours on site',
      },
    },
    nodes: [
      {
        node_id: 'N28_ENT',
        name: 'N28 Main Entrance',
        role: 'entrance',
        node_type: 'entrance',
        selectable: true,
        is_portal: true,
        building_id: 'N28',
        level: 1,
        indoor_x: 1015.0,
        indoor_y: 355.0,
        lat: 1.563941,
        lon: 103.638064,
        observed_date: today,
        verification_status: 'verified',
        notes: 'Shared outdoor/indoor Aras 1 main foyer entrance',
      },
      {
        node_id: 'N28_BRIDGE',
        name: 'N28 Connecting Bridge Portal',
        role: 'entrance',
        node_type: 'junction',
        selectable: true,
        is_portal: true,
        building_id: 'N28',
        level: 1,
        indoor_x: 480.0,
        indoor_y: 352.0,
        lat: 1.564330,
        lon: 103.637878,
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Aras 1 portal to covered bridge toward N28A Level 2',
      },
      {
        node_id: 'N28A_ENT',
        name: 'N28A Main Entrance',
        role: 'entrance',
        node_type: 'entrance',
        selectable: true,
        is_portal: true,
        building_id: 'N28A',
        level: 1,
        indoor_x: 758.0,
        indoor_y: 362.0,
        lat: 1.564727,
        lon: 103.637297,
        observed_date: today,
        verification_status: 'verified',
        notes: 'Shared outdoor/indoor Aras 1 main lobby entrance',
      },
      {
        node_id: 'N28A_L2',
        name: 'N28A Level 2 Bridge Landing',
        role: 'entrance',
        node_type: 'junction',
        selectable: true,
        is_portal: true,
        building_id: 'N28A',
        level: 2,
        indoor_x: 962.0,
        indoor_y: 252.0,
        lat: 1.564685,
        lon: 103.637470,
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Aras 2 bridge landing from N28',
      },
    ],
    edges: [],
  };
}

function nextId(prefix, existingSet) {
  let idx = 1;
  while (existingSet.has(`${prefix}_${String(idx).padStart(2, '0')}`)) idx++;
  return `${prefix}_${String(idx).padStart(2, '0')}`;
}

export function normalizeNodeTypeForExport(node) {
  if (node.role === 'entrance' || node.node_type === 'entrance') return 'entrance';
  if (node.selectable) return 'level';
  return 'junction';
}

export function formatNodeForExport(node) {
  const nodeType = normalizeNodeTypeForExport(node);
  // Per location_service._is_unnamed_transit_junction: internal non-selectable junctions
  // export name === node_id so they stay out of the route planner dropdown, while preserving
  // any descriptive label in notes and ensuring role keywords exist for indoor_service.py.
  const exportName =
    nodeType === 'junction' && !node.selectable
      ? node.node_id
      : (node.name || node.node_id).trim();

  let notes = String(node.notes || '').trim();
  if (nodeType === 'junction' && !node.selectable && node.name && node.name !== node.node_id) {
    if (!notes.includes(node.name)) {
      notes = notes ? `${node.name}; ${notes}` : node.name;
    }
  }
  const combinedText = `${node.node_id} ${exportName} ${notes}`.toLowerCase();
  if (node.role === 'lift' && !/\b(lift|elevator|lif)\b/.test(combinedText)) {
    notes = notes ? `[lift] ${notes}` : '[lift]';
  } else if (node.role === 'stairs' && !/(stair|tangga)/.test(combinedText)) {
    notes = notes ? `[stairs] ${notes}` : '[stairs]';
  } else if (node.role === 'ramp' && !/ramp/.test(combinedText)) {
    notes = notes ? `[ramp] ${notes}` : '[ramp]';
  }

  return {
    node_id: node.node_id,
    name: exportName,
    node_type: nodeType,
    building_id: node.building_id || '',
    level: Number(node.level || 1),
    lat: node.lat ?? '',
    lon: node.lon ?? '',
    indoor_x: Math.round(Number(node.indoor_x) * 10) / 10,
    indoor_y: Math.round(Number(node.indoor_y) * 10) / 10,
    source: 'field_survey',
    osm_ref: '',
    observed_date: node.observed_date || '',
    verification_status: node.verification_status || 'unverified',
    notes,
  };
}

function isStepFreeWheelchairEdge(edge) {
  if (edge.is_blocked === 'yes' || edge.in_service === 'no') return false;
  if (edge.edge_type === 'stairs' || edge.stairs === 'yes') return false;
  if (edge.stair_count !== '' && edge.stair_count != null && Number(edge.stair_count) > 0) return false;
  if (edge.kerb === 'uncut') return false;
  if (edge.width_m !== '' && edge.width_m != null && Number(edge.width_m) < WHEELCHAIR_MIN_WIDTH_M) return false;
  if (edge.slope_deg !== '' && edge.slope_deg != null && Number(edge.slope_deg) > WHEELCHAIR_MAX_SLOPE_DEG) return false;
  return true;
}

/**
 * Audit connectivity, step-free wheelchair reachability from entrances,
 * and A* straight-line admissibility for a building.
 */
export function auditBuildingAccessibility(state, buildingId) {
  const bNodes = state.nodes.filter(n => n.building_id === buildingId);
  const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
  const bNodeIds = new Set(bNodes.map(n => n.node_id));
  const bEdges = state.edges.filter(e => bNodeIds.has(e.from_node) || bNodeIds.has(e.to_node));

  const portals = bNodes.filter(n => n.role === 'entrance' || n.node_type === 'entrance' || n.is_portal);
  const destinations = bNodes.filter(
    n => n.selectable && !portals.some(p => p.node_id === n.node_id)
  );

  const adjAll = new Map();
  const adjWheelchair = new Map();
  for (const n of state.nodes) {
    adjAll.set(n.node_id, []);
    adjWheelchair.set(n.node_id, []);
  }
  const warnings = [];

  for (const e of bEdges) {
    const u = nodeById.get(e.from_node);
    const v = nodeById.get(e.to_node);
    if (!u || !v) continue;

    if (e.is_blocked !== 'yes' && e.in_service !== 'no') {
      adjAll.get(u.node_id)?.push(v.node_id);
      adjAll.get(v.node_id)?.push(u.node_id);
    }
    if (isStepFreeWheelchairEdge(e)) {
      adjWheelchair.get(u.node_id)?.push(v.node_id);
      adjWheelchair.get(v.node_id)?.push(u.node_id);
    }

    const straight = haversineMeters(Number(u.lat), Number(u.lon), Number(v.lat), Number(v.lon));
    if (Number(e.distance_m) + ADMISSIBILITY_TOLERANCE_M < straight) {
      warnings.push(
        `Edge ${e.edge_id}: distance ${e.distance_m}m is shorter than straight-line ${straight.toFixed(1)}m.`
      );
    }
    if (e.width_m === '' || e.width_m == null) {
      warnings.push(`Edge ${e.edge_id}: narrowest width_m not measured yet (unknown).`);
    }
  }

  function bfs(adj, seeds) {
    const seen = new Set(seeds);
    const queue = [...seeds];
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

  const portalIds = portals.map(p => p.node_id);
  const reachedAny = bfs(adjAll, portalIds);
  const reachedWc = bfs(adjWheelchair, portalIds);

  const isolatedNodes = bNodes.filter(
    n => !portalIds.includes(n.node_id) && !reachedAny.has(n.node_id)
  );
  if (isolatedNodes.length) {
    warnings.push(
      `${isolatedNodes.length} node(s) in ${buildingId} are disconnected from entrances (${isolatedNodes
        .slice(0, 3)
        .map(n => n.node_id)
        .join(', ')}).`
    );
  }

  const wcReachedCount = destinations.filter(d => reachedWc.has(d.node_id)).length;

  let badgeText = '';
  let ok = true;
  if (destinations.length === 0) {
    if (isolatedNodes.length > 0) {
      ok = false;
      badgeText = `${isolatedNodes.length} unconnected indoor node(s)`;
    } else {
      badgeText = `${portals.length} portal(s) anchored · ready to add rooms`;
    }
  } else if (wcReachedCount === destinations.length && isolatedNodes.length === 0) {
    badgeText = `All ${destinations.length} room(s) step-free from entrance`;
  } else {
    ok = false;
    badgeText = `${wcReachedCount}/${destinations.length} room(s) step-free · ${isolatedNodes.length} isolated`;
  }

  return {
    ok: ok && warnings.every(w => !w.includes('shorter than straight-line') && !w.includes('disconnected')),
    badgeText,
    warnings,
    destinationsCount: destinations.length,
    stepFreeCount: wcReachedCount,
  };
}

/**
 * Clone a vertical shaft node (lift / stairs / ramp) across selected target floors
 * and link sequential vertical edges (e.g., L1 <-> L2 <-> L3).
 */
export function cloneVerticalShaft(
  state,
  sourceNode,
  {
    targetLevels = [1, 2, 3, 4, 5],
    edgeType = 'lift',
    perFloorDistM = null,
    stairCountPerFloor = '20',
    widthM = '1.5',
    openHours = '',
    inService = 'yes',
  } = {},
  catalogList = FALLBACK_BUILDINGS
) {
  const levels = [...new Set(targetLevels.map(Number))]
    .filter(l => l >= 1 && l <= 5)
    .sort((a, b) => a - b);
  if (levels.length < 2) return { createdNodes: 0, createdEdges: 0 };

  const existingNodeIds = new Set(state.nodes.map(n => n.node_id));
  const existingEdgeIds = new Set(state.edges.map(e => e.edge_id));
  const shaftRole = edgeType === 'stairs' ? 'stairs' : edgeType === 'ramp' ? 'ramp' : 'lift';
  const baseStem = sourceNode.node_id
    .replace(new RegExp(`^${sourceNode.building_id}_L\\d+_`, 'i'), '')
    .replace(/^L\d+_/i, '');

  const nodesByLevel = new Map();
  nodesByLevel.set(Number(sourceNode.level), sourceNode);
  let createdNodes = 0;

  for (const lvl of levels) {
    if (nodesByLevel.has(lvl)) continue;
    // Reuse an existing node of the same role within 8px on that floor if already placed
    const near = state.nodes.find(
      n =>
        n.building_id === sourceNode.building_id &&
        Number(n.level) === lvl &&
        n.role === shaftRole &&
        Math.hypot(n.indoor_x - sourceNode.indoor_x, n.indoor_y - sourceNode.indoor_y) <= 8
    );
    if (near) {
      nodesByLevel.set(lvl, near);
      continue;
    }

    let candidateId = `${sourceNode.building_id}_L${lvl}_${baseStem}`;
    if (existingNodeIds.has(candidateId)) {
      candidateId = nextId(`${sourceNode.building_id}_L${lvl}_${ROLE_META[shaftRole].prefix}`, existingNodeIds);
    }
    existingNodeIds.add(candidateId);

    const cleanTitle = (sourceNode.name || baseStem)
      .replace(/\(Aras\s*\d+\)/gi, '')
      .replace(/\bAras\s*\d+\b/gi, '')
      .replace(/\bL\d+\b/gi, '')
      .trim();
    const proj = projectIndoorToWgs84(
      sourceNode.building_id,
      sourceNode.indoor_x,
      sourceNode.indoor_y,
      catalogList
    );

    const cloned = {
      node_id: candidateId,
      name: `${cleanTitle || candidateId} (Aras ${lvl})`,
      role: shaftRole,
      node_type: sourceNode.selectable ? 'level' : 'junction',
      selectable: Boolean(sourceNode.selectable),
      is_portal: false,
      building_id: sourceNode.building_id,
      level: lvl,
      indoor_x: sourceNode.indoor_x,
      indoor_y: sourceNode.indoor_y,
      lat: proj.lat,
      lon: proj.lon,
      observed_date: state.session.observed_date,
      verification_status: state.session.verification_status,
      notes: sourceNode.notes || '',
    };
    state.nodes.push(cloned);
    nodesByLevel.set(lvl, cloned);
    createdNodes++;
  }

  let createdEdges = 0;
  for (let i = 0; i < levels.length - 1; i++) {
    const nA = nodesByLevel.get(levels[i]);
    const nB = nodesByLevel.get(levels[i + 1]);
    if (!nA || !nB) continue;

    const alreadyLinked = state.edges.some(
      e =>
        e.edge_type === edgeType &&
        ((e.from_node === nA.node_id && e.to_node === nB.node_id) ||
          (e.from_node === nB.node_id && e.to_node === nA.node_id))
    );
    if (alreadyLinked) continue;

    const preset = EDGE_PRESETS[edgeType] || EDGE_PRESETS.lift;
    const floorSpan = Math.abs(Number(nB.level) - Number(nA.level));
    const dist =
      perFloorDistM && Number(perFloorDistM) > 0
        ? Math.round(Number(perFloorDistM) * floorSpan * 10) / 10
        : estimateEdgeDistanceM(nA, nB, edgeType, catalogList);

    const eid = nextId(
      `E_${sourceNode.building_id}_${edgeType.toUpperCase()}_L${nA.level}_L${nB.level}`,
      existingEdgeIds
    );
    existingEdgeIds.add(eid);

    state.edges.push({
      edge_id: eid,
      from_node: nA.node_id,
      to_node: nB.node_id,
      edge_type: edgeType,
      distance_m: dist,
      stairs: preset.stairs,
      stair_count: edgeType === 'stairs' ? String(Number(stairCountPerFloor || 20) * floorSpan) : '',
      ramp: preset.ramp,
      slope_deg: preset.slope_deg,
      width_m: widthM || '',
      surface: preset.surface,
      kerb: preset.kerb,
      covered: 'yes',
      slippery_when_wet: 'no',
      obstacles: 'none',
      open_hours: edgeType === 'lift' ? openHours : '',
      in_service: inService,
      is_blocked: 'no',
      surveyor: state.session.surveyor || '',
      observed_date: state.session.observed_date || '',
      verification_status: state.session.verification_status || 'unverified',
      notes: `${sourceNode.building_id} vertical ${edgeType} Aras ${nA.level} <-> Aras ${nB.level}`,
    });
    createdEdges++;
  }

  return { createdNodes, createdEdges };
}

function csvEscape(val) {
  const s = val == null ? '' : String(val);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

/**
 * Export buildings.csv, nodes.csv, and edges.csv formatted for scripts/init_database.py --csv-dir.
 */
export function buildCsvBundle(state) {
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
  for (const rawNode of state.nodes) {
    const formatted = formatNodeForExport(rawNode);
    nodeRows.push(nodeHeaders.map(h => csvEscape(formatted[h])).join(','));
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
    'kerb',
    'covered',
    'slippery_when_wet',
    'obstacles',
    'shared_with_vehicles',
    'open_hours',
    'in_service',
    'is_blocked',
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
      u && v ? haversineMeters(Number(u.lat), Number(u.lon), Number(v.lat), Number(v.lon)) : 0.1;
    const safeDist = Math.max(
      Number(e.distance_m) || 1.0,
      Math.ceil(minStraight * 100) / 100
    );
    const rowObj = {
      edge_id: e.edge_id,
      from_node: e.from_node,
      to_node: e.to_node,
      edge_type: e.edge_type || 'corridor',
      distance_m: safeDist,
      stairs: e.stairs || '',
      stair_count: e.stair_count ?? '',
      ramp: e.ramp || '',
      slope_deg: e.slope_deg ?? '',
      width_m: e.width_m ?? '',
      surface: e.surface || '',
      kerb: e.kerb || '',
      covered: e.covered || 'yes',
      slippery_when_wet: e.slippery_when_wet || '',
      obstacles: e.obstacles || '',
      shared_with_vehicles: 'no',
      open_hours: e.open_hours || '',
      in_service: e.in_service || 'yes',
      is_blocked: e.is_blocked || 'no',
      source: 'field_survey',
      osm_ref: '',
      observed_date: e.observed_date || today,
      verification_status: e.verification_status || 'unverified',
      surveyor: e.surveyor || state.session?.surveyor || '',
      notes: e.notes || '',
    };
    edgeRows.push(edgeHeaders.map(h => csvEscape(rowObj[h])).join(','));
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
    const bEntrances = state.nodes
      .filter(
        n =>
          n.building_id === bId &&
          (n.role === 'entrance' || n.node_type === 'entrance' || n.is_portal)
      )
      .map(n => n.node_id);
    const rowObj = {
      building_id: bId,
      name: b.name || bId,
      description: b.description || '',
      entrance_node_ids: bEntrances.join(';'),
      step_free_entrance_ids: b.step_free_entrance_ids || bEntrances.join(';'),
      lift_available: b.lift_available || 'unknown',
      lift_open: b.lift_open || '',
      lift_close: b.lift_close || '',
      lift_days: b.lift_days || 'daily',
      ramp_locations: b.ramp_locations || '',
      accessible_toilet: b.accessible_toilet || 'unknown',
      facilities: b.facilities || '',
      source: 'field_survey',
      observed_date: today,
      verification_status: state.session?.verification_status || 'unverified',
      notes: b.notes || '',
    };
    bldgRows.push(bldgHeaders.map(h => csvEscape(rowObj[h])).join(','));
  }

  return {
    nodesCsv: nodeRows.join('\n') + '\n',
    edgesCsv: edgeRows.join('\n') + '\n',
    buildingsCsv: bldgRows.join('\n') + '\n',
  };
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

function roleIconSvg(role) {
  switch (role) {
    case 'lift':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="3" width="14" height="18" rx="2"/><path d="m9 10 3-3 3 3M9 14l3 3 3-3"/></svg>';
    case 'stairs':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 19h4v-4h4v-4h4V7h4"/></svg>';
    case 'entrance':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 4h5v16h-5M4 12h11m-4-4 4 4-4 4"/></svg>';
    case 'ramp':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18 21 8v10H3Z"/></svg>';
    case 'room':
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="5" width="16" height="14" rx="2"/><circle cx="15" cy="12" r="1.2"/></svg>';
    default:
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="4"/></svg>';
  }
}

function pixelToLatLng(x, y, floorHeight) {
  return [floorHeight - Number(y), Number(x)];
}

function initBrowserApp() {
  const mapEl = document.getElementById('survey-map');
  if (!mapEl) return;

  let catalog = [...FALLBACK_BUILDINGS];
  let state = null;
  try {
    state = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
  } catch {
    state = null;
  }
  if (!state || !Array.isArray(state.nodes) || !Array.isArray(state.edges)) {
    state = createStarterState();
  }
  if (!state.session) {
    state.session = createStarterState().session;
  }
  if (!state.buildings) {
    state.buildings = createStarterState().buildings;
  }

  let activeBuildingId = 'N28';
  let activeLevel = 1;
  let mode = 'select'; // 'select' | 'add-node' | 'add-edge'
  let addRole = 'room';
  let selected = null; // { type: 'node' | 'edge', id: string }
  let pendingFromNodeId = null;
  let showLabels = true;
  let showGhost = true;

  let map = null;
  let imageOverlay = null;
  let ghostLayer = null;
  let edgeLayer = null;
  let nodeLayer = null;
  let toastTimer = null;

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Ignore private-browsing quota errors
    }
  }

  function showToast(msg) {
    const el = document.getElementById('survey-toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.hidden = true;
    }, 3400);
  }

  function getActiveBuilding() {
    return getBuildingMeta(activeBuildingId, catalog);
  }

  function getActiveFloor() {
    const b = getActiveBuilding();
    return b.floors.find(f => Number(f.level) === Number(activeLevel)) || b.floors[0];
  }

  function fitFloorplan() {
    const floor = getActiveFloor();
    if (!map || !floor) return;
    map.fitBounds(
      [
        [0, 0],
        [floor.height, floor.width],
      ],
      { paddingTopLeft: [36, 72], paddingBottomRight: [74, 52], animate: false }
    );
  }

  function updateCanvasHeader(cursorX = null, cursorY = null) {
    const b = getActiveBuilding();
    const floor = getActiveFloor();
    const scale = buildingScaleMPerPx(activeBuildingId, catalog);
    const titleEl = document.getElementById('canvas-bldg-title');
    const coordEl = document.getElementById('canvas-coords');
    if (titleEl) titleEl.textContent = `Block ${b.name} · ${floor.label}`;
    if (coordEl) {
      const xy =
        cursorX != null && cursorY != null
          ? `x=${cursorX}, y=${cursorY}`
          : `${floor.width}×${floor.height}px`;
      coordEl.textContent = `${xy} · ~${scale.toFixed(3)} m/px`;
    }
  }

  function updateConnectBanner() {
    const banner = document.getElementById('connect-banner');
    const textEl = document.getElementById('connect-banner-text');
    if (!banner || !textEl) return;
    if (mode === 'add-edge' && pendingFromNodeId) {
      const src = state.nodes.find(n => n.node_id === pendingFromNodeId);
      if (src) {
        banner.hidden = false;
        textEl.textContent = `From ${src.node_id} (${src.building_id} · Aras ${src.level}) → tap target node on this or another floor`;
        return;
      }
    }
    banner.hidden = true;
  }

  function setMode(nextMode) {
    mode = nextMode;
    if (mode !== 'add-edge') pendingFromNodeId = null;
    document.querySelectorAll('.survey-mode-btn').forEach(btn => {
      const active = btn.dataset.mode === mode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    mapEl.classList.toggle('is-crosshair', mode === 'add-node');
    const hintEl = document.getElementById('mode-hint');
    if (hintEl) {
      if (mode === 'select') {
        hintEl.textContent =
          'Click any node or corridor line to edit its surveyed attributes, or drag any pin to fine-tune its floorplan coordinates.';
      } else if (mode === 'add-node') {
        hintEl.textContent = `Tap anywhere on ${activeBuildingId} Aras ${activeLevel} to place a new ${ROLE_META[addRole].label} node.`;
      } else if (mode === 'add-edge') {
        hintEl.textContent =
          'Tap the first node, then tap the second node (you may switch floors or buildings in between to connect lifts, stairs or bridges).';
      }
    }
    updateConnectBanner();
    redrawCanvas();
  }

  function setAddRole(role) {
    if (!ROLE_META[role]) return;
    addRole = role;
    document.querySelectorAll('.role-chip').forEach(btn => {
      const active = btn.dataset.role === addRole;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    if (mode !== 'add-node') {
      setMode('add-node');
    } else {
      const hintEl = document.getElementById('mode-hint');
      if (hintEl) {
        hintEl.textContent = `Tap anywhere on ${activeBuildingId} Aras ${activeLevel} to place a new ${ROLE_META[addRole].label} node.`;
      }
    }
  }

  function renderBuildingCapsule() {
    const host = document.getElementById('bldg-switcher');
    if (!host) return;
    host.innerHTML = '';
    for (const b of catalog) {
      const count = state.nodes.filter(n => n.building_id === b.building_id).length;
      const btn = document.createElement('button');
      btn.type = 'button';
      const isOpen = b.building_id === activeBuildingId;
      btn.className = `indoor-pill-btn ${isOpen ? 'is-open' : ''}`;
      btn.setAttribute('aria-pressed', String(isOpen));
      btn.textContent = `${b.name} (${count})`;
      btn.addEventListener('click', () => {
        if (b.building_id === activeBuildingId) return;
        activeBuildingId = b.building_id;
        activeLevel = 1;
        refreshFloorOverlay({ refit: true });
      });
      host.append(btn);
    }
  }

  function renderFloorRail() {
    const host = document.getElementById('floor-rail-list');
    if (!host) return;
    host.innerHTML = '';
    const b = getActiveBuilding();
    const sorted = [...b.floors].sort((x, y) => y.level - x.level);
    for (const fl of sorted) {
      const count = state.nodes.filter(
        n => n.building_id === activeBuildingId && Number(n.level) === Number(fl.level)
      ).length;
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'indoor-floor-btn';
      btn.setAttribute('aria-pressed', String(Number(fl.level) === Number(activeLevel)));
      btn.title = `${b.name} · ${fl.label} (${count} nodes)`;
      btn.setAttribute('aria-label', `${b.name} ${fl.label}, ${count} nodes`);

      const num = document.createElement('span');
      num.textContent = String(fl.level);
      btn.append(num);

      if (count > 0) {
        const pill = document.createElement('span');
        pill.className = 'floor-count-pill';
        pill.textContent = String(count);
        btn.append(pill);
      }

      btn.addEventListener('click', () => {
        if (Number(fl.level) === Number(activeLevel)) return;
        activeLevel = Number(fl.level);
        refreshFloorOverlay({ refit: false });
      });
      host.append(btn);
    }
  }

  function updateDiagnostics() {
    const floorNodes = state.nodes.filter(
      n => n.building_id === activeBuildingId && Number(n.level) === Number(activeLevel)
    );
    const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));
    const floorEdges = state.edges.filter(e => {
      const u = nodeMap.get(e.from_node);
      const v = nodeMap.get(e.to_node);
      return (
        (u && u.building_id === activeBuildingId && Number(u.level) === Number(activeLevel)) ||
        (v && v.building_id === activeBuildingId && Number(v.level) === Number(activeLevel))
      );
    });

    const floorStatEl = document.getElementById('stat-floor-counts');
    const totalStatEl = document.getElementById('stat-total-counts');
    if (floorStatEl) {
      floorStatEl.textContent = `${activeBuildingId} Aras ${activeLevel}: ${floorNodes.length} nodes · ${floorEdges.length} edges`;
    }
    if (totalStatEl) {
      totalStatEl.textContent = `Total: ${state.nodes.length}N · ${state.edges.length}E`;
    }

    const audit = auditBuildingAccessibility(state, activeBuildingId);
    const badge = document.getElementById('audit-reachability');
    if (badge) {
      badge.textContent = `${activeBuildingId}: ${audit.badgeText}`;
      badge.className = `audit-badge ${audit.ok ? 'is-ok' : 'is-warn'}`;
    }

    const warnList = document.getElementById('audit-warnings');
    if (warnList) {
      warnList.innerHTML = '';
      const topWarnings = audit.warnings.slice(0, 3);
      warnList.hidden = topWarnings.length === 0;
      for (const w of topWarnings) {
        const li = document.createElement('li');
        li.textContent = w;
        warnList.append(li);
      }
    }
  }

  function createEdgeBetween(fromId, toId) {
    if (!fromId || !toId || fromId === toId) return;
    const nA = state.nodes.find(n => n.node_id === fromId);
    const nB = state.nodes.find(n => n.node_id === toId);
    if (!nA || !nB) return;

    const existing = state.edges.find(
      e =>
        (e.from_node === fromId && e.to_node === toId) ||
        (e.from_node === toId && e.to_node === fromId)
    );
    if (existing) {
      selected = { type: 'edge', id: existing.edge_id };
      pendingFromNodeId = null;
      updateConnectBanner();
      renderAll();
      showToast(`Selected existing edge ${existing.edge_id}`);
      return;
    }

    let inferredType = 'corridor';
    if (nA.building_id !== nB.building_id) {
      inferredType = 'bridge';
    } else if (Number(nA.level) !== Number(nB.level)) {
      if (nA.role === 'stairs' || nB.role === 'stairs') inferredType = 'stairs';
      else if (nA.role === 'ramp' || nB.role === 'ramp') inferredType = 'ramp';
      else inferredType = 'lift';
    } else if (nA.role === 'ramp' && nB.role === 'ramp') {
      inferredType = 'ramp';
    }

    const preset = EDGE_PRESETS[inferredType] || EDGE_PRESETS.corridor;
    const existingIds = new Set(state.edges.map(e => e.edge_id));
    const prefix =
      nA.building_id === nB.building_id
        ? `E_${nA.building_id}_L${nA.level}`
        : `E_BRIDGE_${nA.building_id}_${nB.building_id}`;
    const edgeId = nextId(prefix, existingIds);
    const dist = estimateEdgeDistanceM(nA, nB, inferredType, catalog);
    const bMeta = state.buildings[nA.building_id] || {};
    const liftHours =
      inferredType === 'lift' && bMeta.lift_open && bMeta.lift_close
        ? `${bMeta.lift_open}-${bMeta.lift_close}`
        : '';

    const newEdge = {
      edge_id: edgeId,
      from_node: fromId,
      to_node: toId,
      edge_type: preset.edge_type,
      distance_m: dist,
      stairs: preset.stairs,
      stair_count: preset.stair_count,
      ramp: preset.ramp,
      slope_deg: preset.slope_deg,
      width_m: '',
      surface: preset.surface,
      kerb: preset.kerb,
      covered: preset.covered,
      slippery_when_wet: preset.slippery_when_wet,
      obstacles: '',
      open_hours: liftHours,
      in_service: preset.in_service,
      is_blocked: preset.is_blocked,
      surveyor: state.session.surveyor || '',
      observed_date: state.session.observed_date || '',
      verification_status: state.session.verification_status || 'unverified',
      notes: '',
    };

    state.edges.push(newEdge);
    pendingFromNodeId = null;
    selected = { type: 'edge', id: edgeId };
    saveState();
    updateConnectBanner();
    renderAll();
    showToast(`Created ${inferredType} edge ${edgeId} (${dist} m)`);
  }

  function placeNewNodeAt(x, y) {
    const existingIds = new Set(state.nodes.map(n => n.node_id));
    const roleCfg = ROLE_META[addRole] || ROLE_META.room;
    const nodeId = nextId(`${activeBuildingId}_L${activeLevel}_${roleCfg.prefix}`, existingIds);
    const proj = projectIndoorToWgs84(activeBuildingId, x, y, catalog);

    const defaultName =
      addRole === 'junction'
        ? nodeId
        : addRole === 'lift'
          ? `${activeBuildingId} Lift (Aras ${activeLevel})`
          : addRole === 'stairs'
            ? `${activeBuildingId} Stairs (Aras ${activeLevel})`
            : addRole === 'entrance'
              ? `${activeBuildingId} Aras ${activeLevel} Entrance`
              : `${activeBuildingId}-${activeLevel}01 Room`;

    const newNode = {
      node_id: nodeId,
      name: defaultName,
      role: addRole,
      node_type:
        addRole === 'entrance' ? 'entrance' : roleCfg.defaultSelectable ? 'level' : 'junction',
      selectable: roleCfg.defaultSelectable,
      is_portal: addRole === 'entrance',
      building_id: activeBuildingId,
      level: Number(activeLevel),
      indoor_x: x,
      indoor_y: y,
      lat: proj.lat,
      lon: proj.lon,
      observed_date: state.session.observed_date || '',
      verification_status: state.session.verification_status || 'unverified',
      notes: '',
    };

    state.nodes.push(newNode);
    selected = { type: 'node', id: nodeId };
    saveState();
    renderAll();
    showToast(`Added ${nodeId} at (${x}, ${y})`);
  }

  function redrawCanvas() {
    if (!map || !ghostLayer || !edgeLayer || !nodeLayer) return;
    ghostLayer.clearLayers();
    edgeLayer.clearLayers();
    nodeLayer.clearLayers();

    const floor = getActiveFloor();
    if (!floor) return;
    const H = floor.height;
    const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));

    // 1. Optional ghost pins from adjacent floors (L-1 and L+1) for vertical shaft alignment
    if (showGhost) {
      const adjNodes = state.nodes.filter(
        n =>
          n.building_id === activeBuildingId &&
          Math.abs(Number(n.level) - Number(activeLevel)) === 1 &&
          (n.role === 'lift' || n.role === 'stairs' || n.role === 'ramp' || n.role === 'entrance')
      );
      for (const gn of adjNodes) {
        const pos = pixelToLatLng(gn.indoor_x, gn.indoor_y, H);
        const ghostEl = `<div class="s-ghost-pin" title="${escapeHtml(gn.node_id)} (Aras ${gn.level})">L${gn.level}</div>`;
        L.marker(pos, {
          interactive: false,
          icon: L.divIcon({ className: 's-node-icon', html: ghostEl, iconSize: [0, 0] }),
        }).addTo(ghostLayer);
      }
    }

    // 2. Same-floor edges drawn as interactive polylines
    for (const edge of state.edges) {
      const u = nodeMap.get(edge.from_node);
      const v = nodeMap.get(edge.to_node);
      if (!u || !v) continue;
      if (
        u.building_id !== activeBuildingId ||
        v.building_id !== activeBuildingId ||
        Number(u.level) !== Number(activeLevel) ||
        Number(v.level) !== Number(activeLevel)
      ) {
        continue;
      }

      const isSel = selected?.type === 'edge' && selected.id === edge.edge_id;
      const hasBarrier =
        edge.is_blocked === 'yes' ||
        edge.in_service === 'no' ||
        edge.stairs === 'yes' ||
        edge.edge_type === 'stairs' ||
        edge.kerb === 'uncut';
      const color = isSel ? '#76243c' : hasBarrier ? '#b43c3c' : '#277464';

      const pts = [
        pixelToLatLng(u.indoor_x, u.indoor_y, H),
        pixelToLatLng(v.indoor_x, v.indoor_y, H),
      ];
      if (isSel) {
        L.polyline(pts, { color: '#ffffff', weight: 11, opacity: 0.95, interactive: false }).addTo(
          edgeLayer
        );
      }
      const poly = L.polyline(pts, {
        color,
        weight: isSel ? 6 : 4,
        opacity: 0.92,
        dashArray: edge.is_blocked === 'yes' || edge.in_service === 'no' ? '5 6' : null,
      }).addTo(edgeLayer);

      poly.on('click', evt => {
        L.DomEvent.stopPropagation(evt);
        selected = { type: 'edge', id: edge.edge_id };
        renderEditor();
        redrawCanvas();
      });

      if (showLabels) {
        const mid = [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2];
        L.tooltip({ permanent: true, direction: 'center', className: 's-edge-label' })
          .setLatLng(mid)
          .setContent(`${edge.edge_id} · ${edge.distance_m}m`)
          .addTo(edgeLayer);
      }
    }

    // 3. Current floor nodes + vertical/bridge link badges
    const floorNodes = state.nodes.filter(
      n => n.building_id === activeBuildingId && Number(n.level) === Number(activeLevel)
    );
    for (const node of floorNodes) {
      const isSel = selected?.type === 'node' && selected.id === node.node_id;
      const isPendingFrom = pendingFromNodeId === node.node_id;
      const pos = pixelToLatLng(node.indoor_x, node.indoor_y, H);

      // Find vertical or cross-building edges attached to this node
      const crossLinks = [];
      for (const e of state.edges) {
        if (e.from_node !== node.node_id && e.to_node !== node.node_id) continue;
        const otherId = e.from_node === node.node_id ? e.to_node : e.from_node;
        const other = nodeMap.get(otherId);
        if (!other) continue;
        if (other.building_id !== node.building_id) {
          crossLinks.push(`⇄${other.building_id}`);
        } else if (Number(other.level) !== Number(node.level)) {
          crossLinks.push(`L${other.level}`);
        }
      }

      const pinDiv = document.createElement('div');
      pinDiv.className = [
        's-pin',
        `role-${node.role || 'junction'}`,
        isSel ? 'is-selected' : '',
        isPendingFrom ? 'is-pending-from' : '',
      ]
        .filter(Boolean)
        .join(' ');
      pinDiv.innerHTML = roleIconSvg(node.role);

      if (showLabels || isSel || isPendingFrom) {
        const tag = document.createElement('span');
        tag.className = 's-pin-tag';
        tag.textContent = node.selectable && node.name ? node.name : node.node_id;
        pinDiv.append(tag);
      }
      if (crossLinks.length > 0) {
        const vBadge = document.createElement('span');
        vBadge.className = 's-vertical-badge';
        vBadge.textContent = `↕ ${[...new Set(crossLinks)].join(',')}`;
        pinDiv.append(vBadge);
      }

      const marker = L.marker(pos, {
        draggable: mode === 'select',
        icon: L.divIcon({ className: 's-node-icon', html: pinDiv, iconSize: [0, 0] }),
        title: `${node.node_id} (${node.name})`,
        zIndexOffset: isSel || isPendingFrom ? 500 : 0,
      }).addTo(nodeLayer);

      marker.on('click', evt => {
        L.DomEvent.stopPropagation(evt);
        if (mode === 'add-edge') {
          if (!pendingFromNodeId) {
            pendingFromNodeId = node.node_id;
            updateConnectBanner();
            redrawCanvas();
          } else if (pendingFromNodeId === node.node_id) {
            pendingFromNodeId = null;
            updateConnectBanner();
            redrawCanvas();
          } else {
            createEdgeBetween(pendingFromNodeId, node.node_id);
          }
          return;
        }
        selected = { type: 'node', id: node.node_id };
        renderEditor();
        redrawCanvas();
      });

      marker.on('dragend', () => {
        const ll = marker.getLatLng();
        const nx = Math.max(0, Math.min(floor.width, Math.round(ll.lng)));
        const ny = Math.max(0, Math.min(floor.height, Math.round(H - ll.lat)));
        node.indoor_x = nx;
        node.indoor_y = ny;
        if (!node.is_portal) {
          const proj = projectIndoorToWgs84(node.building_id, nx, ny, catalog);
          node.lat = proj.lat;
          node.lon = proj.lon;
        }
        // Keep connected edge distances admissible when a pin moves
        for (const e of state.edges) {
          if (e.from_node === node.node_id || e.to_node === node.node_id) {
            const u = nodeMap.get(e.from_node);
            const v = nodeMap.get(e.to_node);
            if (u && v) {
              const straight = haversineMeters(
                Number(u.lat),
                Number(u.lon),
                Number(v.lat),
                Number(v.lon)
              );
              if (Number(e.distance_m) < straight) {
                e.distance_m = estimateEdgeDistanceM(u, v, e.edge_type, catalog);
              }
            }
          }
        }
        selected = { type: 'node', id: node.node_id };
        saveState();
        renderAll();
      });
    }
  }

  function refreshFloorOverlay({ refit = false } = {}) {
    const floor = getActiveFloor();
    if (!map || !floor) return;
    const bounds = [
      [0, 0],
      [floor.height, floor.width],
    ];
    if (imageOverlay) map.removeLayer(imageOverlay);
    imageOverlay = L.imageOverlay(floor.image_url, bounds).addTo(map);
    map.setMaxBounds([
      [-floor.height * 0.35, -floor.width * 0.35],
      [floor.height * 1.35, floor.width * 1.35],
    ]);
    renderAll();
    if (refit) {
      requestAnimationFrame(() => {
        map.invalidateSize();
        fitFloorplan();
      });
    }
  }

  function renderBuildingMetaInputs() {
    const host = document.getElementById('building-meta-host');
    if (!host) return;
    const b = state.buildings[activeBuildingId] || {
      building_id: activeBuildingId,
      name: activeBuildingId,
      lift_available: 'unknown',
      lift_open: '',
      lift_close: '',
      accessible_toilet: 'unknown',
      ramp_locations: '',
    };
    state.buildings[activeBuildingId] = b;

    const opt = (cur, vals) =>
      vals
        .map(v => `<option value="${v}" ${(cur || 'unknown') === v ? 'selected' : ''}>${v}</option>`)
        .join('');

    host.innerHTML = `
      <div class="s-field" style="margin-top:8px;">
        <label>Active building frame (${escapeHtml(activeBuildingId)} for <code>buildings.csv</code>)</label>
      </div>
      <div class="survey-grid-2">
        <div class="s-field">
          <label for="bm-lift">Lift available</label>
          <select id="bm-lift">${opt(b.lift_available, ['yes', 'no', 'unknown'])}</select>
        </div>
        <div class="s-field">
          <label for="bm-toilet">Accessible toilet</label>
          <select id="bm-toilet">${opt(b.accessible_toilet, ['yes', 'no', 'unknown'])}</select>
        </div>
      </div>
      <div class="survey-grid-2">
        <div class="s-field">
          <label for="bm-open">Lift open (HH:MM)</label>
          <input id="bm-open" type="text" placeholder="07:30" value="${escapeHtml(b.lift_open || '')}">
        </div>
        <div class="s-field">
          <label for="bm-close">Lift close (HH:MM)</label>
          <input id="bm-close" type="text" placeholder="22:00" value="${escapeHtml(b.lift_close || '')}">
        </div>
      </div>
      <div class="s-field">
        <label for="bm-ramps">Ramp locations / building notes</label>
        <input id="bm-ramps" type="text" placeholder="e.g. Side ramp near west lobby" value="${escapeHtml(b.ramp_locations || '')}">
      </div>
    `;

    const bind = (id, key) => {
      document.getElementById(id)?.addEventListener('change', ev => {
        b[key] = ev.target.value.trim();
        saveState();
      });
    };
    bind('bm-lift', 'lift_available');
    bind('bm-toilet', 'accessible_toilet');
    bind('bm-open', 'lift_open');
    bind('bm-close', 'lift_close');
    bind('bm-ramps', 'ramp_locations');
  }

  function renderFloorInventory(host) {
    const floorNodes = state.nodes.filter(
      n => n.building_id === activeBuildingId && Number(n.level) === Number(activeLevel)
    );
    const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));
    const relatedEdges = state.edges.filter(e => {
      const u = nodeMap.get(e.from_node);
      const v = nodeMap.get(e.to_node);
      return (
        (u && u.building_id === activeBuildingId && Number(u.level) === Number(activeLevel)) ||
        (v && v.building_id === activeBuildingId && Number(v.level) === Number(activeLevel))
      );
    });

    const card = document.createElement('section');
    card.className = 'survey-card';
    card.innerHTML = `
      <div class="survey-card-header">
        <h2>${escapeHtml(activeBuildingId)} · Aras ${activeLevel} inventory</h2>
        <span class="tag-pill">${floorNodes.length}N · ${relatedEdges.length}E</span>
      </div>
      <p class="s-help">Tap any node or edge below (including cross-floor lift/stair shafts) to edit it, or switch to <strong>2. + Node</strong> to place new pins.</p>
    `;

    const list = document.createElement('ul');
    list.className = 'inventory-list';

    for (const n of floorNodes) {
      const li = document.createElement('li');
      li.className = 'inventory-item';
      const main = document.createElement('div');
      main.className = 'inventory-item-main';
      const st = document.createElement('strong');
      st.textContent = `${n.node_id} · ${n.name || n.node_id}`;
      const sub = document.createElement('span');
      sub.textContent = `${ROLE_META[n.role]?.label || n.role} · (${n.indoor_x}, ${n.indoor_y}) · ${
        n.selectable ? 'Destination' : 'Transit only'
      }`;
      main.append(st, sub);

      const editBtn = document.createElement('button');
      editBtn.type = 'button';
      editBtn.className = 's-btn s-btn-outline s-btn-sm';
      editBtn.style.flex = '0 0 auto';
      editBtn.textContent = 'Edit';
      editBtn.addEventListener('click', () => {
        selected = { type: 'node', id: n.node_id };
        renderEditor();
        redrawCanvas();
      });
      li.append(main, editBtn);
      list.append(li);
    }

    for (const e of relatedEdges) {
      const u = nodeMap.get(e.from_node);
      const v = nodeMap.get(e.to_node);
      const isCrossFloor = u && v && (u.level !== v.level || u.building_id !== v.building_id);
      const li = document.createElement('li');
      li.className = 'inventory-item';
      const main = document.createElement('div');
      main.className = 'inventory-item-main';
      const st = document.createElement('strong');
      st.textContent = `${e.edge_id} (${e.edge_type})`;
      const sub = document.createElement('span');
      sub.textContent = `${e.from_node} ↔ ${e.to_node} · ${e.distance_m}m${
        isCrossFloor ? ' · Cross-floor/building' : ''
      }`;
      main.append(st, sub);

      const editBtn = document.createElement('button');
      editBtn.type = 'button';
      editBtn.className = 's-btn s-btn-outline s-btn-sm';
      editBtn.style.flex = '0 0 auto';
      editBtn.textContent = 'Edit';
      editBtn.addEventListener('click', () => {
        selected = { type: 'edge', id: e.edge_id };
        renderEditor();
        redrawCanvas();
      });
      li.append(main, editBtn);
      list.append(li);
    }

    if (!floorNodes.length && !relatedEdges.length) {
      const empty = document.createElement('li');
      empty.className = 'inventory-item';
      empty.textContent = 'No indoor nodes recorded on this floor yet.';
      list.append(empty);
    }

    card.append(list);
    host.append(card);
  }

  function renderNodeEditor(host, node) {
    const roleOpts = Object.entries(ROLE_META)
      .map(
        ([k, v]) =>
          `<option value="${k}" ${node.role === k ? 'selected' : ''}>${escapeHtml(v.label)}</option>`
      )
      .join('');
    const verOpts = ['unverified', 'verified', 'disputed']
      .map(
        v => `<option value="${v}" ${node.verification_status === v ? 'selected' : ''}>${v}</option>`
      )
      .join('');

    const badgeClass = node.is_portal ? 'is-portal' : node.selectable ? 'is-dest' : '';
    const badgeLabel = node.is_portal
      ? 'Shared portal'
      : node.selectable
        ? 'Selectable destination'
        : 'Internal junction';

    const connectedEdges = state.edges.filter(
      e => e.from_node === node.node_id || e.to_node === node.node_id
    );

    const card = document.createElement('section');
    card.className = 'survey-card';
    card.innerHTML = `
      <div class="survey-card-header">
        <h2>Edit Node · ${escapeHtml(node.node_id)}</h2>
        <span class="tag-pill ${badgeClass}">${badgeLabel}</span>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="nd-id">Node ID</label>
          <input id="nd-id" type="text" value="${escapeHtml(node.node_id)}">
        </div>
        <div class="s-field">
          <label for="nd-role">Indoor role</label>
          <select id="nd-role">${roleOpts}</select>
        </div>
      </div>

      <div class="s-field">
        <label for="nd-name">Display name (room code / facility label)</label>
        <input id="nd-name" type="text" value="${escapeHtml(node.name || '')}" placeholder="e.g. AI Research Lab (N28-301)">
      </div>

      <label class="s-check-row">
        <input id="nd-selectable" type="checkbox" ${node.selectable || node.role === 'entrance' ? 'checked' : ''} ${node.role === 'entrance' ? 'disabled' : ''}>
        <span>
          <strong>Selectable as Start / Destination in planner</strong>
          <small>Enable for rooms, offices, toilets &amp; entrances; uncheck for raw corridor turns or lift shaft corners.</small>
        </span>
      </label>

      <div class="survey-grid-3">
        <div class="s-field">
          <label for="nd-level">Floor (Aras)</label>
          <select id="nd-level">
            ${[1, 2, 3, 4, 5]
              .map(l => `<option value="${l}" ${Number(node.level) === l ? 'selected' : ''}>Aras ${l}</option>`)
              .join('')}
          </select>
        </div>
        <div class="s-field">
          <label for="nd-x">indoor_x (px)</label>
          <input id="nd-x" type="number" step="1" value="${node.indoor_x}">
        </div>
        <div class="s-field">
          <label for="nd-y">indoor_y (px)</label>
          <input id="nd-y" type="number" step="1" value="${node.indoor_y}">
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="nd-lat">WGS84 Latitude</label>
          <input id="nd-lat" type="number" step="0.000001" value="${node.lat}">
        </div>
        <div class="s-field">
          <label for="nd-lon">WGS84 Longitude</label>
          <input id="nd-lon" type="number" step="0.000001" value="${node.lon}">
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="nd-ver">Verification</label>
          <select id="nd-ver">${verOpts}</select>
        </div>
        <div class="s-field">
          <label for="nd-date">Observed date</label>
          <input id="nd-date" type="date" value="${escapeHtml(node.observed_date || state.session.observed_date)}">
        </div>
      </div>

      <div class="s-field">
        <label for="nd-notes">Field notes (door width, signage, access rules)</label>
        <input id="nd-notes" type="text" value="${escapeHtml(node.notes || '')}" placeholder="e.g. Automatic sliding door, step-free">
      </div>

      <div class="s-btn-row">
        <button type="button" class="s-btn s-btn-primary" id="btn-apply-node">Save node</button>
        <button type="button" class="s-btn s-btn-outline" id="btn-start-edge-here">+ Link edge</button>
        <button type="button" class="s-btn s-btn-danger" id="btn-delete-node">Delete</button>
      </div>
      <div class="s-btn-row" style="margin-top:6px;">
        <button type="button" class="s-btn s-btn-subtle" id="btn-close-node">Back to floor list</button>
      </div>
    `;

    // Vertical Shaft Cloner (Lift / Stairs / Ramp across Aras 1-5!)
    if (node.role === 'lift' || node.role === 'stairs' || node.role === 'ramp') {
      const shaftEdgeType = node.role === 'stairs' ? 'stairs' : node.role === 'ramp' ? 'ramp' : 'lift';
      const bMeta = state.buildings[node.building_id] || {};
      const defaultHours =
        shaftEdgeType === 'lift' && bMeta.lift_open && bMeta.lift_close
          ? `${bMeta.lift_open}-${bMeta.lift_close}`
          : '';
      const shaftDiv = document.createElement('div');
      shaftDiv.className = 'shaft-box';
      shaftDiv.innerHTML = `
        <h3>Clone vertical ${escapeHtml(shaftEdgeType)} shaft across floors</h3>
        <p class="s-help" style="margin-top:0;">Creates aligned ${escapeHtml(shaftEdgeType)} landings at (${node.indoor_x}, ${node.indoor_y}) and links sequential vertical edges automatically.</p>
        <div class="shaft-floors-row">
          ${[1, 2, 3, 4, 5]
            .map(
              l =>
                `<label class="shaft-floor-pill"><input type="checkbox" class="shaft-lvl-cb" value="${l}" checked> L${l}</label>`
            )
            .join('')}
        </div>
        <div class="survey-grid-2">
          <div class="s-field">
            <label for="sh-width">Clear width (m)</label>
            <input id="sh-width" type="number" step="0.05" value="${shaftEdgeType === 'lift' ? '1.2' : '1.5'}">
          </div>
          ${
            shaftEdgeType === 'stairs'
              ? `<div class="s-field"><label for="sh-steps">Steps per floor</label><input id="sh-steps" type="number" value="22"></div>`
              : `<div class="s-field"><label for="sh-hours">Open hours</label><input id="sh-hours" type="text" placeholder="07:30-22:00" value="${escapeHtml(defaultHours)}"></div>`
          }
        </div>
        <button type="button" class="s-btn s-btn-outline s-btn-sm" id="btn-clone-shaft" style="width:100%;">Generate multi-floor ${escapeHtml(shaftEdgeType)} shaft</button>
      `;
      card.append(shaftDiv);
    }

    // Connected edges quick list (crucial for selecting 0-pixel vertical lift/stair edges!)
    if (connectedEdges.length > 0) {
      const connWrap = document.createElement('div');
      connWrap.style.marginTop = '12px';
      connWrap.innerHTML = `<h3 style="margin-bottom:4px;">Connected edges (${connectedEdges.length})</h3>`;
      const ul = document.createElement('ul');
      ul.className = 'inventory-list';
      const nodeMap = new Map(state.nodes.map(n => [n.node_id, n]));
      for (const ce of connectedEdges) {
        const otherId = ce.from_node === node.node_id ? ce.to_node : ce.from_node;
        const other = nodeMap.get(otherId);
        const li = document.createElement('li');
        li.className = 'inventory-item';
        const info = document.createElement('div');
        info.className = 'inventory-item-main';
        const st = document.createElement('strong');
        st.textContent = `${ce.edge_id} (${ce.edge_type} · ${ce.distance_m}m)`;
        const sp = document.createElement('span');
        sp.textContent = other
          ? `↔ ${other.node_id} (${other.building_id} · Aras ${other.level})`
          : `↔ ${otherId}`;
        info.append(st, sp);

        const btnWrap = document.createElement('div');
        btnWrap.style.display = 'flex';
        btnWrap.style.gap = '4px';

        if (other && (other.building_id !== activeBuildingId || Number(other.level) !== Number(activeLevel))) {
          const jumpBtn = document.createElement('button');
          jumpBtn.type = 'button';
          jumpBtn.className = 's-btn s-btn-subtle s-btn-sm';
          jumpBtn.textContent = `Go L${other.level}`;
          jumpBtn.addEventListener('click', () => {
            activeBuildingId = other.building_id;
            activeLevel = Number(other.level);
            selected = { type: 'node', id: other.node_id };
            refreshFloorOverlay({ refit: false });
          });
          btnWrap.append(jumpBtn);
        }

        const openEdgeBtn = document.createElement('button');
        openEdgeBtn.type = 'button';
        openEdgeBtn.className = 's-btn s-btn-outline s-btn-sm';
        openEdgeBtn.textContent = 'Edit';
        openEdgeBtn.addEventListener('click', () => {
          selected = { type: 'edge', id: ce.edge_id };
          renderEditor();
          redrawCanvas();
        });
        btnWrap.append(openEdgeBtn);
        li.append(info, btnWrap);
        ul.append(li);
      }
      connWrap.append(ul);
      card.append(connWrap);
    }

    host.append(card);

    document.getElementById('nd-role')?.addEventListener('change', ev => {
      const nextRole = ev.target.value;
      const selCb = document.getElementById('nd-selectable');
      if (selCb) {
        if (nextRole === 'entrance') {
          selCb.checked = true;
          selCb.disabled = true;
        } else {
          selCb.disabled = false;
          selCb.checked = ROLE_META[nextRole]?.defaultSelectable ?? false;
        }
      }
    });

    document.getElementById('btn-apply-node')?.addEventListener('click', () => {
      const newId = document.getElementById('nd-id').value.trim();
      if (!newId) {
        showToast('Node ID cannot be empty.');
        return;
      }
      if (newId !== node.node_id && state.nodes.some(n => n.node_id === newId)) {
        showToast(`Node ID "${newId}" already exists.`);
        return;
      }
      const oldId = node.node_id;
      const nextRole = document.getElementById('nd-role').value;
      const nextLevel = Number(document.getElementById('nd-level').value) || 1;
      const nx = Number(document.getElementById('nd-x').value) || 0;
      const ny = Number(document.getElementById('nd-y').value) || 0;
      const coordChanged = nx !== node.indoor_x || ny !== node.indoor_y;

      node.node_id = newId;
      node.role = nextRole;
      node.selectable =
        nextRole === 'entrance' ? true : Boolean(document.getElementById('nd-selectable').checked);
      node.node_type = normalizeNodeTypeForExport(node);
      node.name = document.getElementById('nd-name').value.trim() || newId;
      node.level = nextLevel;
      node.indoor_x = nx;
      node.indoor_y = ny;

      if (coordChanged && !node.is_portal) {
        const proj = projectIndoorToWgs84(node.building_id, nx, ny, catalog);
        node.lat = proj.lat;
        node.lon = proj.lon;
      } else {
        node.lat = Number(document.getElementById('nd-lat').value) || node.lat;
        node.lon = Number(document.getElementById('nd-lon').value) || node.lon;
      }

      node.verification_status = document.getElementById('nd-ver').value;
      node.observed_date = document.getElementById('nd-date').value;
      node.notes = document.getElementById('nd-notes').value.trim();

      if (oldId !== newId) {
        for (const e of state.edges) {
          if (e.from_node === oldId) e.from_node = newId;
          if (e.to_node === oldId) e.to_node = newId;
        }
        selected.id = newId;
      }
      if (nextLevel !== Number(activeLevel)) {
        activeLevel = nextLevel;
        refreshFloorOverlay({ refit: false });
      } else {
        saveState();
        renderAll();
      }
      showToast(`Saved node ${node.node_id}`);
    });

    document.getElementById('btn-start-edge-here')?.addEventListener('click', () => {
      pendingFromNodeId = node.node_id;
      setMode('add-edge');
    });

    document.getElementById('btn-delete-node')?.addEventListener('click', () => {
      state.nodes = state.nodes.filter(n => n.node_id !== node.node_id);
      state.edges = state.edges.filter(
        e => e.from_node !== node.node_id && e.to_node !== node.node_id
      );
      if (pendingFromNodeId === node.node_id) pendingFromNodeId = null;
      selected = null;
      saveState();
      renderAll();
      showToast(`Deleted ${node.node_id} and its attached edges`);
    });

    document.getElementById('btn-close-node')?.addEventListener('click', () => {
      selected = null;
      renderAll();
    });

    document.getElementById('btn-clone-shaft')?.addEventListener('click', () => {
      const targetLevels = [...card.querySelectorAll('.shaft-lvl-cb:checked')].map(cb =>
        Number(cb.value)
      );
      const shaftEdgeType =
        node.role === 'stairs' ? 'stairs' : node.role === 'ramp' ? 'ramp' : 'lift';
      const widthM = document.getElementById('sh-width')?.value.trim() || '';
      const stairCountPerFloor = document.getElementById('sh-steps')?.value.trim() || '22';
      const openHours = document.getElementById('sh-hours')?.value.trim() || '';
      const res = cloneVerticalShaft(
        state,
        node,
        {
          targetLevels,
          edgeType: shaftEdgeType,
          widthM,
          stairCountPerFloor,
          openHours,
        },
        catalog
      );
      saveState();
      renderAll();
      showToast(`Generated ${res.createdNodes} landing(s) & ${res.createdEdges} vertical edge(s)`);
    });
  }

  function renderEdgeEditor(host, edge) {
    const nA = state.nodes.find(n => n.node_id === edge.from_node);
    const nB = state.nodes.find(n => n.node_id === edge.to_node);
    const minStraight =
      nA && nB
        ? Math.round(haversineMeters(Number(nA.lat), Number(nA.lon), Number(nB.lat), Number(nB.lon)) * 10) / 10
        : 0.5;

    const sel = (cur, items) =>
      items
        .map(([val, text]) => `<option value="${val}" ${(cur ?? '') === val ? 'selected' : ''}>${text}</option>`)
        .join('');

    const inlineWarnings = [];
    if (Number(edge.distance_m) + ADMISSIBILITY_TOLERANCE_M < minStraight) {
      inlineWarnings.push(
        `Distance (${edge.distance_m}m) is below straight-line distance (${minStraight}m); CSV export will clamp to ${minStraight}m for A* admissibility.`
      );
    }
    if (edge.width_m !== '' && edge.width_m != null && Number(edge.width_m) < WHEELCHAIR_MIN_WIDTH_M) {
      inlineWarnings.push(
        `Clear width ${edge.width_m}m < ${WHEELCHAIR_MIN_WIDTH_M}m triggers Wheelchair hard rule R7.`
      );
    }
    if (edge.kerb === 'uncut') {
      inlineWarnings.push('Uncut kerb excludes Wheelchair (R2) and Stroller (R4).');
    }

    const card = document.createElement('section');
    card.className = 'survey-card';
    card.innerHTML = `
      <div class="survey-card-header">
        <h2>Edit Edge · ${escapeHtml(edge.edge_id)}</h2>
        <span class="tag-pill">${escapeHtml(edge.edge_type)}</span>
      </div>
      <p class="s-help" style="margin-top:-4px;">
        <strong>${escapeHtml(edge.from_node)}</strong>${nA ? ` (${nA.building_id} L${nA.level})` : ''}
        ↔ <strong>${escapeHtml(edge.to_node)}</strong>${nB ? ` (${nB.building_id} L${nB.level})` : ''}
        · Bidirectional (<code>_REV</code> auto-created on DB import)
      </p>

      <div class="edge-preset-strip" aria-label="Quick indoor edge presets">
        ${Object.entries(EDGE_PRESETS)
          .map(
            ([k, p]) =>
              `<button type="button" class="edge-preset-btn" data-epreset="${k}">${escapeHtml(p.label)}</button>`
          )
          .join('')}
      </div>

      ${
        inlineWarnings.length
          ? `<div class="s-warn-inline">${inlineWarnings.map(escapeHtml).join('<br>')}</div>`
          : ''
      }

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="ed-id">Edge ID</label>
          <input id="ed-id" type="text" value="${escapeHtml(edge.edge_id)}">
        </div>
        <div class="s-field">
          <label for="ed-type">Edge type</label>
          <select id="ed-type">
            ${sel(edge.edge_type, [
              ['corridor', 'corridor'],
              ['lift', 'lift'],
              ['stairs', 'stairs'],
              ['ramp', 'ramp'],
              ['bridge', 'bridge'],
              ['walkway', 'walkway'],
            ])}
          </select>
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="ed-dist">Distance (m, min ${minStraight})</label>
          <input id="ed-dist" type="number" step="0.1" min="0.1" value="${edge.distance_m}">
        </div>
        <div class="s-field">
          <label for="ed-width">Narrowest width (m)</label>
          <input id="ed-width" type="number" step="0.05" min="0.3" placeholder="tape measure" value="${escapeHtml(edge.width_m ?? '')}">
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="ed-stairs">Stairs (R1 / R3)</label>
          <select id="ed-stairs">
            ${sel(edge.stairs, [
              ['', '(blank / unknown)'],
              ['no', 'no (step-free)'],
              ['yes', 'yes (has steps)'],
            ])}
          </select>
        </div>
        <div class="s-field">
          <label for="ed-scount">Stair count</label>
          <input id="ed-scount" type="number" min="0" placeholder="step count" value="${escapeHtml(edge.stair_count ?? '')}">
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="ed-ramp">Ramp</label>
          <select id="ed-ramp">
            ${sel(edge.ramp, [
              ['', '(blank / unknown)'],
              ['no', 'no'],
              ['yes', 'yes'],
            ])}
          </select>
        </div>
        <div class="s-field">
          <label for="ed-slope">Steepest slope (deg, R8)</label>
          <input id="ed-slope" type="number" step="0.1" min="0" max="45" placeholder="inclinometer" value="${escapeHtml(edge.slope_deg ?? '')}">
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="ed-kerb">Kerb / threshold (R2 / R4)</label>
          <select id="ed-kerb">
            ${sel(edge.kerb, [
              ['', '(blank / unknown)'],
              ['none', 'none (flush floor)'],
              ['cut', 'cut / bevelled'],
              ['uncut', 'uncut step lip'],
            ])}
          </select>
        </div>
        <div class="s-field">
          <label for="ed-surface">Floor surface</label>
          <select id="ed-surface">
            ${sel(edge.surface, [
              ['', '(blank / unknown)'],
              ['tiles', 'tiles (indoor)'],
              ['smooth_paved', 'smooth_paved'],
              ['rough_paved', 'rough_paved'],
            ])}
          </select>
        </div>
      </div>

      <div class="survey-grid-2">
        <div class="s-field">
          <label for="ed-covered">Rain shelter</label>
          <select id="ed-covered">
            ${sel(edge.covered, [
              ['yes', 'yes (fully indoor)'],
              ['partial', 'partial (open-sided bridge)'],
              ['no', 'no (exposed)'],
              ['', '(blank / unknown)'],
            ])}
          </select>
        </div>
        <div class="s-field">
          <label for="ed-slippery">Slippery when wet</label>
          <select id="ed-slippery">
            ${sel(edge.slippery_when_wet, [
              ['', '(blank / unknown)'],
              ['no', 'no'],
              ['yes', 'yes'],
            ])}
          </select>
        </div>
      </div>

      <div class="survey-grid-3">
        <div class="s-field">
          <label for="ed-hours">Open hours (R6)</label>
          <input id="ed-hours" type="text" placeholder="07:30-22:00" value="${escapeHtml(edge.open_hours || '')}">
        </div>
        <div class="s-field">
          <label for="ed-service">In service (R6)</label>
          <select id="ed-service">${sel(edge.in_service || 'yes', [['yes', 'yes (working)'], ['no', 'no (broken)']])}</select>
        </div>
        <div class="s-field">
          <label for="ed-blocked">Blocked (R5)</label>
          <select id="ed-blocked">${sel(edge.is_blocked || 'no', [['no', 'no (open)'], ['yes', 'yes (blocked)']])}</select>
        </div>
      </div>

      <div class="s-field">
        <label for="ed-obs">Fixed / recurring obstacles</label>
        <input id="ed-obs" type="text" placeholder="Write 'none' if checked clear, or describe barrier" value="${escapeHtml(edge.obstacles || '')}">
      </div>

      <div class="survey-grid-3">
        <div class="s-field">
          <label for="ed-surveyor">Surveyor</label>
          <input id="ed-surveyor" type="text" value="${escapeHtml(edge.surveyor || state.session.surveyor)}">
        </div>
        <div class="s-field">
          <label for="ed-ver">Verification</label>
          <select id="ed-ver">
            ${sel(edge.verification_status || 'unverified', [
              ['unverified', 'unverified'],
              ['verified', 'verified'],
              ['disputed', 'disputed'],
            ])}
          </select>
        </div>
        <div class="s-field">
          <label for="ed-date">Observed</label>
          <input id="ed-date" type="date" value="${escapeHtml(edge.observed_date || state.session.observed_date)}">
        </div>
      </div>

      <div class="s-field">
        <label for="ed-notes">Notes</label>
        <input id="ed-notes" type="text" value="${escapeHtml(edge.notes || '')}" placeholder="e.g. Heavy fire door at west end">
      </div>

      <div class="s-btn-row">
        <button type="button" class="s-btn s-btn-primary" id="btn-apply-edge">Save edge</button>
        <button type="button" class="s-btn s-btn-outline" id="btn-recalc-dist">Scale dist</button>
        <button type="button" class="s-btn s-btn-danger" id="btn-delete-edge">Delete</button>
      </div>
      <div class="s-btn-row" style="margin-top:6px;">
        <button type="button" class="s-btn s-btn-subtle" id="btn-close-edge">Back to floor list</button>
      </div>
    `;
    host.append(card);

    card.querySelectorAll('[data-epreset]').forEach(btn => {
      btn.addEventListener('click', () => {
        const p = EDGE_PRESETS[btn.dataset.epreset];
        if (!p) return;
        document.getElementById('ed-type').value = p.edge_type;
        document.getElementById('ed-stairs').value = p.stairs;
        document.getElementById('ed-scount').value = p.stair_count;
        document.getElementById('ed-ramp').value = p.ramp;
        document.getElementById('ed-slope').value = p.slope_deg;
        document.getElementById('ed-surface').value = p.surface;
        document.getElementById('ed-kerb').value = p.kerb;
        document.getElementById('ed-covered').value = p.covered;
        document.getElementById('ed-slippery').value = p.slippery_when_wet;
        document.getElementById('ed-service').value = p.in_service;
        document.getElementById('ed-blocked').value = p.is_blocked;
      });
    });

    document.getElementById('btn-recalc-dist')?.addEventListener('click', () => {
      const etype = document.getElementById('ed-type').value;
      document.getElementById('ed-dist').value = estimateEdgeDistanceM(nA, nB, etype, catalog);
    });

    document.getElementById('btn-apply-edge')?.addEventListener('click', () => {
      const newId = document.getElementById('ed-id').value.trim();
      if (!newId) {
        showToast('Edge ID cannot be empty.');
        return;
      }
      if (newId !== edge.edge_id && state.edges.some(e => e.edge_id === newId)) {
        showToast(`Edge ID "${newId}" already exists.`);
        return;
      }
      edge.edge_id = newId;
      edge.edge_type = document.getElementById('ed-type').value;
      edge.distance_m = Math.max(
        0.5,
        Number(document.getElementById('ed-dist').value) || minStraight || 1.0
      );
      edge.width_m = document.getElementById('ed-width').value.trim();
      edge.stairs = document.getElementById('ed-stairs').value;
      edge.stair_count = document.getElementById('ed-scount').value.trim();
      edge.ramp = document.getElementById('ed-ramp').value;
      edge.slope_deg = document.getElementById('ed-slope').value.trim();
      edge.kerb = document.getElementById('ed-kerb').value;
      edge.surface = document.getElementById('ed-surface').value;
      edge.covered = document.getElementById('ed-covered').value;
      edge.slippery_when_wet = document.getElementById('ed-slippery').value;
      edge.open_hours = document.getElementById('ed-hours').value.trim();
      edge.in_service = document.getElementById('ed-service').value;
      edge.is_blocked = document.getElementById('ed-blocked').value;
      edge.obstacles = document.getElementById('ed-obs').value.trim();
      edge.surveyor = document.getElementById('ed-surveyor').value.trim();
      edge.verification_status = document.getElementById('ed-ver').value;
      edge.observed_date = document.getElementById('ed-date').value;
      edge.notes = document.getElementById('ed-notes').value.trim();

      selected = { type: 'edge', id: newId };
      saveState();
      renderAll();
      showToast(`Saved edge ${edge.edge_id}`);
    });

    document.getElementById('btn-delete-edge')?.addEventListener('click', () => {
      state.edges = state.edges.filter(e => e.edge_id !== edge.edge_id);
      selected = null;
      saveState();
      renderAll();
      showToast(`Deleted edge ${edge.edge_id}`);
    });

    document.getElementById('btn-close-edge')?.addEventListener('click', () => {
      selected = null;
      renderAll();
    });
  }

  function renderEditor() {
    const host = document.getElementById('editor-host');
    if (!host) return;
    host.innerHTML = '';

    if (selected?.type === 'node') {
      const node = state.nodes.find(n => n.node_id === selected.id);
      if (node) {
        renderNodeEditor(host, node);
        return;
      }
      selected = null;
    }

    if (selected?.type === 'edge') {
      const edge = state.edges.find(e => e.edge_id === selected.id);
      if (edge) {
        renderEdgeEditor(host, edge);
        return;
      }
      selected = null;
    }

    renderFloorInventory(host);
  }

  function renderAll() {
    updateCanvasHeader();
    renderBuildingCapsule();
    renderFloorRail();
    renderBuildingMetaInputs();
    updateDiagnostics();
    renderEditor();
    redrawCanvas();
  }

  function downloadFile(filename, content, mime = 'text/csv;charset=utf-8') {
    const blob = new Blob([content], { type: mime });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = filename;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1200);
  }

  async function syncCatalogAndPortals({ showNotification = false } = {}) {
    try {
      const res = await fetch('/api/indoor/buildings', { cache: 'no-store' });
      if (!res.ok) return;
      const data = await res.json();
      if (!Array.isArray(data?.buildings) || !data.buildings.length) return;

      // Preserve anchor definitions while adopting server floorplan image URLs & dimensions
      catalog = data.buildings.map(srv => {
        const fb = FALLBACK_BUILDINGS.find(f => f.building_id === srv.building_id);
        return {
          ...srv,
          anchors: fb?.anchors || [],
        };
      });

      const knownNodes = new Set(state.nodes.map(n => n.node_id));
      let importedNodes = 0;
      for (const b of data.buildings) {
        for (const fl of b.floors || []) {
          for (const srvNode of fl.nodes || []) {
            if (!knownNodes.has(srvNode.node_id)) {
              knownNodes.add(srvNode.node_id);
              state.nodes.push({
                node_id: srvNode.node_id,
                name: srvNode.name || srvNode.node_id,
                role: srvNode.role || 'junction',
                node_type: srvNode.node_type || 'level',
                selectable: Boolean(srvNode.selectable),
                is_portal: srvNode.role === 'entrance' || srvNode.node_type === 'entrance',
                building_id: srvNode.building_id,
                level: Number(srvNode.level || fl.level),
                indoor_x: Number(srvNode.indoor_x),
                indoor_y: Number(srvNode.indoor_y),
                lat: srvNode.position?.[0] ?? b.reference_position?.[0] ?? 1.563941,
                lon: srvNode.position?.[1] ?? b.reference_position?.[1] ?? 103.638064,
                observed_date: state.session.observed_date,
                verification_status: srvNode.verification_status || 'unverified',
                notes: srvNode.notes || '',
              });
              importedNodes++;
            }
          }
        }
      }
      if (importedNodes > 0) saveState();
      refreshFloorOverlay({ refit: false });
      if (showNotification) {
        showToast(
          importedNodes > 0
            ? `Synced ${importedNodes} indoor node(s) from database`
            : 'All database indoor portals are already present'
        );
      }
    } catch {
      if (showNotification) showToast('Offline mode: using built-in floorplan catalog');
    }
  }

  // Initialize Leaflet L.CRS.Simple map
  if (!window.L) {
    const hint = document.getElementById('mode-hint');
    if (hint) {
      hint.textContent =
        'Leaflet could not load (check internet connection for CDN). Saved draft JSON/CSV export remains intact.';
    }
    return;
  }

  map = L.map(mapEl, {
    crs: L.CRS.Simple,
    minZoom: -2,
    maxZoom: 3,
    zoomSnap: 0.25,
    zoomDelta: 0.5,
    zoomControl: false,
    attributionControl: false,
  });
  ghostLayer = L.layerGroup().addTo(map);
  edgeLayer = L.layerGroup().addTo(map);
  nodeLayer = L.layerGroup().addTo(map);

  map.on('mousemove', evt => {
    const floor = getActiveFloor();
    if (!floor) return;
    const x = Math.round(evt.latlng.lng);
    const y = Math.round(floor.height - evt.latlng.lat);
    if (x >= 0 && y >= 0 && x <= floor.width && y <= floor.height) {
      updateCanvasHeader(x, y);
    }
  });

  map.on('click', evt => {
    const floor = getActiveFloor();
    if (!floor) return;
    const x = Math.round(evt.latlng.lng);
    const y = Math.round(floor.height - evt.latlng.lat);
    if (x < 0 || y < 0 || x > floor.width || y > floor.height) return;

    if (mode === 'add-node') {
      placeNewNodeAt(x, y);
    } else if (mode === 'select' && selected) {
      selected = null;
      renderEditor();
      redrawCanvas();
    }
  });

  new ResizeObserver(() => {
    if (map) map.invalidateSize();
  }).observe(mapEl);

  // Bind UI controls
  document.querySelectorAll('.survey-mode-btn').forEach(btn => {
    btn.addEventListener('click', () => setMode(btn.dataset.mode));
  });
  document.querySelectorAll('.role-chip').forEach(btn => {
    btn.addEventListener('click', () => setAddRole(btn.dataset.role));
  });

  document.getElementById('btn-cancel-connect')?.addEventListener('click', () => {
    pendingFromNodeId = null;
    updateConnectBanner();
    redrawCanvas();
  });

  document.getElementById('btn-zoom-in')?.addEventListener('click', () => map.zoomIn());
  document.getElementById('btn-zoom-out')?.addEventListener('click', () => map.zoomOut());
  document.getElementById('btn-fit-floor')?.addEventListener('click', fitFloorplan);

  document.getElementById('btn-toggle-labels')?.addEventListener('click', ev => {
    showLabels = !showLabels;
    ev.currentTarget.setAttribute('aria-pressed', String(showLabels));
    redrawCanvas();
  });
  document.getElementById('btn-toggle-ghost')?.addEventListener('click', ev => {
    showGhost = !showGhost;
    ev.currentTarget.setAttribute('aria-pressed', String(showGhost));
    redrawCanvas();
  });

  // Mobile collapsible bottom sheet
  const sheetToggle = document.getElementById('survey-sheet-toggle');
  const aside = document.getElementById('survey-aside');
  sheetToggle?.addEventListener('click', () => {
    const collapsed = aside.classList.toggle('is-collapsed');
    sheetToggle.setAttribute('aria-expanded', String(!collapsed));
    requestAnimationFrame(() => map?.invalidateSize());
  });

  // Session defaults inputs
  const survInput = document.getElementById('session-surveyor');
  const dateInput = document.getElementById('session-date');
  const verInput = document.getElementById('session-verified');
  if (survInput) {
    survInput.value = state.session.surveyor || 'S1';
    survInput.addEventListener('change', () => {
      state.session.surveyor = survInput.value.trim();
      saveState();
    });
  }
  if (dateInput) {
    dateInput.value = state.session.observed_date || new Date().toISOString().slice(0, 10);
    dateInput.addEventListener('change', () => {
      state.session.observed_date = dateInput.value;
      saveState();
    });
  }
  if (verInput) {
    verInput.value = state.session.verification_status || 'unverified';
    verInput.addEventListener('change', () => {
      state.session.verification_status = verInput.value;
      saveState();
    });
  }

  // Export & Import buttons
  document.getElementById('btn-export-csv')?.addEventListener('click', () => {
    const { nodesCsv, edgesCsv, buildingsCsv } = buildCsvBundle(state);
    downloadFile('nodes.csv', nodesCsv);
    setTimeout(() => downloadFile('edges.csv', edgesCsv), 220);
    setTimeout(() => downloadFile('buildings.csv', buildingsCsv), 440);
    showToast(`Exported nodes.csv (${state.nodes.length}), edges.csv (${state.edges.length}) & buildings.csv`);
  });

  document.getElementById('btn-export-json')?.addEventListener('click', () => {
    const stamp = state.session.observed_date || new Date().toISOString().slice(0, 10);
    downloadFile(
      `indoor_survey_${stamp}.json`,
      JSON.stringify(state, null, 2),
      'application/json;charset=utf-8'
    );
    showToast('Saved indoor survey JSON draft');
  });

  const fileInput = document.getElementById('file-import-json');
  document.getElementById('btn-import-json')?.addEventListener('click', () => fileInput?.click());
  fileInput?.addEventListener('change', ev => {
    const file = ev.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result));
        if (!Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) {
          throw new Error('JSON must contain nodes[] and edges[]');
        }
        // Merge imported nodes & edges by ID so teammates surveying N28 and N28A can combine work
        const nodeById = new Map(state.nodes.map(n => [n.node_id, n]));
        for (const n of parsed.nodes) {
          if (n?.node_id) nodeById.set(n.node_id, n);
        }
        const edgeById = new Map(state.edges.map(e => [e.edge_id, e]));
        for (const e of parsed.edges) {
          if (e?.edge_id) edgeById.set(e.edge_id, e);
        }
        state.nodes = [...nodeById.values()];
        state.edges = [...edgeById.values()];
        if (parsed.buildings) {
          state.buildings = { ...state.buildings, ...parsed.buildings };
        }
        selected = null;
        saveState();
        renderAll();
        showToast(`Merged ${parsed.nodes.length} nodes & ${parsed.edges.length} edges`);
      } catch (err) {
        showToast(`Import failed: ${err.message}`);
      } finally {
        fileInput.value = '';
      }
    };
    reader.readAsText(file);
  });

  document.getElementById('btn-sync-db')?.addEventListener('click', () => {
    syncCatalogAndPortals({ showNotification: true });
  });

  document.getElementById('btn-reset-anchors')?.addEventListener('click', () => {
    if (!window.confirm('Reset indoor survey draft back to the 4 shared building portals?')) return;
    state = createStarterState();
    selected = null;
    pendingFromNodeId = null;
    saveState();
    renderAll();
    showToast('Reset to starter indoor portals');
  });

  // Keyboard shortcuts (1/2/3 modes, Esc cancel) when not typing in an input
  window.addEventListener('keydown', ev => {
    const tag = document.activeElement?.tagName;
    if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') {
      if (ev.key === 'Escape') document.activeElement.blur();
      return;
    }
    if (ev.key === '1') setMode('select');
    else if (ev.key === '2') setMode('add-node');
    else if (ev.key === '3') setMode('add-edge');
    else if (ev.key === 'Escape') {
      if (pendingFromNodeId) {
        pendingFromNodeId = null;
        updateConnectBanner();
        redrawCanvas();
      } else if (selected) {
        selected = null;
        renderEditor();
        redrawCanvas();
      }
    }
  });

  refreshFloorOverlay({ refit: true });
  syncCatalogAndPortals({ showNotification: false });
}

if (typeof window !== 'undefined' && typeof document !== 'undefined') {
  initBrowserApp();
}
