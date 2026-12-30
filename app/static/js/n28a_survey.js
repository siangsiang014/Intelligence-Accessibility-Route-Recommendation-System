// Block N28A Interactive Indoor Node (POI / Room Directory) Field Survey
// Zero-dependency, offline-capable 2D floorplan node editor for UTM Block N28A (Aras 1-5).
// Focused purely on placing & editing room/facility nodes (no edges or route calculation)
// while keeping exact 1152x864 pixel coordinates and Unified CSV v1.0 compatibility with
// app/services/indoor_service.py and scripts/init_database.py.

export const STORAGE_KEY = 'utm_iars_n28a_poi_survey_v1';
export const SCHEMA_VERSION = 'utm-iars-indoor-poi-v1';

export const N28A_DEFAULT_CONFIG = {
  building_id: 'N28A',
  name: 'N28A',
  title: 'Block N28A · Faculty of Computing',
  default_level: 1,
  reference_position: [1.564727, 103.637297],
  image_width: 1152,
  image_height: 864,
  anchors: [
    {
      node_id: 'N28A_ENT',
      name: 'N28A Main Entrance',
      level: 1,
      indoor_x: 758.0,
      indoor_y: 362.0,
      lat: 1.564727,
      lon: 103.637297,
    },
    {
      node_id: 'N28A_L2',
      name: 'N28A Level 2 Bridge to N28',
      level: 2,
      indoor_x: 962.0,
      indoor_y: 252.0,
      lat: 1.564685,
      lon: 103.637470,
    },
  ],
  floors: [1, 2, 3, 4, 5].map(lvl => ({
    level: lvl,
    label: `Aras ${lvl}`,
    short_label: `L${lvl}`,
    image_url: `/static/img/floorplans/n28a_aras${lvl}.png`,
    width: 1152,
    height: 864,
  })),
};

export const NODE_CATEGORIES = {
  lab: {
    label: 'Teaching / Comp Lab',
    short: 'Lab',
    prefix: 'LAB',
    color: '#76243c',
    bg: '#fcf5f7',
    placeholder: 'e.g. Makmal Pengajaran 2',
  },
  lecture: {
    label: 'Lecture Room / Hall',
    short: 'Lecture',
    prefix: 'BK',
    color: '#6d3b96',
    bg: '#f8f4fc',
    placeholder: 'e.g. Bilik Kuliah 4 / Dewan Kuliah',
  },
  office: {
    label: 'Office / Staff',
    short: 'Office',
    prefix: 'OFF',
    color: '#2c5282',
    bg: '#f2f6fb',
    placeholder: 'e.g. Bilik Pensyarah / Pejabat Akademik',
  },
  facility: {
    label: 'Facility / Common',
    short: 'Facility',
    prefix: 'FAC',
    color: '#277464',
    bg: '#f1faf8',
    placeholder: 'e.g. Surau / Student Lounge / Foyer',
  },
  toilet: {
    label: 'Toilet / OKU',
    short: 'Toilet',
    prefix: 'WC',
    color: '#0e7490',
    bg: '#f0fafc',
    placeholder: 'e.g. Tandas OKU / Tandas Lelaki & Perempuan',
  },
  lift: {
    label: 'Lift',
    short: 'Lift',
    prefix: 'LIFT',
    color: '#1f5f8b',
    bg: '#f2f8fd',
    placeholder: 'e.g. N28A Main Passenger Lift',
  },
  stairs: {
    label: 'Stairs',
    short: 'Stairs',
    prefix: 'STAIRS',
    color: '#8a5a10',
    bg: '#fff9ee',
    placeholder: 'e.g. Main Staircase / West Fire Stairs',
  },
  entrance: {
    label: 'Entrance / Bridge',
    short: 'Entrance',
    prefix: 'ENT',
    color: '#276345',
    bg: '#f1faf4',
    placeholder: 'e.g. N28A Main Entrance / Bridge to N28',
  },
};

export const ACCESSIBILITY_TAGS = [
  'Step-free door',
  'OKU Toilet',
  'Lift nearby',
  'Ramp access',
  'Stairs only',
  'Door lip / threshold',
  'Staff / card access',
];

const WHEELCHAIR_LABELS = {
  unknown: { label: 'Access not checked', cls: '' },
  yes: { label: 'Wheelchair step-free', cls: 'is-good' },
  partial: { label: 'Partial / ramp assist', cls: 'is-warn' },
  no: { label: 'Not step-free (steps/narrow)', cls: 'is-bad' },
};

const VERTICAL_GHOST_CATEGORIES = new Set(['lift', 'stairs', 'toilet', 'entrance']);

/**
 * 2-anchor 2D similarity projection mapping N28A floorplan pixels (indoor_x, indoor_y)
 * to WGS84 (lat, lon) calibrated against N28A_ENT and N28A_L2.
 */
export function projectN28AToWgs84(indoorX, indoorY, config = N28A_DEFAULT_CONFIG) {
  const anchors = config?.anchors || N28A_DEFAULT_CONFIG.anchors;
  if (!anchors || anchors.length < 2) {
    const [lat, lon] = config?.reference_position || N28A_DEFAULT_CONFIG.reference_position;
    return { lat, lon, scaleMPerPx: 0.085 };
  }
  const [p1, p2] = anchors;
  const metersPerDegLat = (Math.PI / 180) * 6371000;
  const metersPerDegLon = metersPerDegLat * Math.cos((p1.lat * Math.PI) / 180);

  const u2 = p2.indoor_x - p1.indoor_x;
  const v2 = -(p2.indoor_y - p1.indoor_y);
  const denom = u2 * u2 + v2 * v2;
  if (denom < 1e-6) {
    return { lat: p1.lat, lon: p1.lon, scaleMPerPx: 0.085 };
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

export function generateNodeId(level, category, existingIds) {
  const cat = NODE_CATEGORIES[category] || NODE_CATEGORIES.lab;
  const prefix = `N28A_L${Number(level) || 1}_${cat.prefix}`;
  let idx = 1;
  while (existingIds.has(`${prefix}_${String(idx).padStart(2, '0')}`)) {
    idx++;
  }
  return `${prefix}_${String(idx).padStart(2, '0')}`;
}

export function createStarterState(today = new Date().toISOString().slice(0, 10)) {
  return {
    schema: SCHEMA_VERSION,
    building_id: 'N28A',
    session: {
      surveyor: 'S1',
      observed_date: today,
      default_status: 'verified',
    },
    nodes: [
      {
        node_id: 'N28A_ENT',
        name: 'N28A Main Entrance',
        room_code: 'ENT-L1',
        category: 'entrance',
        level: 1,
        indoor_x: 758,
        indoor_y: 362,
        lat: 1.564727,
        lon: 103.637297,
        description: 'Main ground-floor entrance foyer connected to the outdoor campus walkway.',
        wheelchair_access: 'unknown',
        tags: [],
        open_hours: '',
        is_portal: true,
        surveyor: 'S1',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Shared outdoor/indoor Aras 1 entrance anchor — verify step-free access on site.',
      },
      {
        node_id: 'N28A_L2',
        name: 'N28A Level 2 Bridge to N28',
        room_code: 'BR-L2',
        category: 'entrance',
        level: 2,
        indoor_x: 962,
        indoor_y: 252,
        lat: 1.564685,
        lon: 103.637470,
        description: 'Covered connecting bridge landing linking Block N28A Aras 2 with Block N28.',
        wheelchair_access: 'unknown',
        tags: [],
        open_hours: '',
        is_portal: true,
        surveyor: 'S1',
        observed_date: today,
        verification_status: 'unverified',
        notes: 'Shared bridge portal anchor — verify exact door position on site.',
      },
    ],
  };
}

export function normalizeNode(raw, config = N28A_DEFAULT_CONFIG, fallbackDate = '') {
  const level = Math.max(1, Math.min(5, Number(raw.level) || 1));
  const category = NODE_CATEGORIES[raw.category] ? raw.category : inferCategoryFromText(raw);
  const maxW = config?.image_width || 1152;
  const maxH = config?.image_height || 864;
  const ix = Math.max(0, Math.min(maxW, Math.round(Number(raw.indoor_x) || 0)));
  const iy = Math.max(0, Math.min(maxH, Math.round(Number(raw.indoor_y) || 0)));
  const proj = projectN28AToWgs84(ix, iy, config);

  const rawLat = Number(raw.lat);
  const rawLon = Number(raw.lon);
  const hasValidLatLon =
    Number.isFinite(rawLat) &&
    Number.isFinite(rawLon) &&
    rawLat !== 0 &&
    rawLon !== 0 &&
    Math.abs(rawLat) <= 90 &&
    Math.abs(rawLon) <= 180;

  const wheelchair = ['yes', 'partial', 'no', 'unknown'].includes(raw.wheelchair_access)
    ? raw.wheelchair_access
    : 'unknown';
  const tags = Array.isArray(raw.tags)
    ? raw.tags.map(t => String(t).trim()).filter(Boolean)
    : [];

  return {
    node_id: String(raw.node_id || '').trim() || `N28A_L${level}_NODE_01`,
    name: String(raw.name || '').trim() || String(raw.node_id || 'Unnamed room').trim(),
    room_code: String(raw.room_code || '').trim(),
    category,
    level,
    indoor_x: ix,
    indoor_y: iy,
    lat: hasValidLatLon ? rawLat : proj.lat,
    lon: hasValidLatLon ? rawLon : proj.lon,
    description: String(raw.description || '').trim(),
    wheelchair_access: wheelchair,
    tags,
    open_hours: String(raw.open_hours || '').trim(),
    is_portal: Boolean(raw.is_portal || raw.node_type === 'entrance' || raw.node_id === 'N28A_ENT' || raw.node_id === 'N28A_L2'),
    surveyor: String(raw.surveyor || '').trim(),
    observed_date: String(raw.observed_date || fallbackDate || '').trim(),
    verification_status: raw.verification_status === 'verified' ? 'verified' : 'unverified',
    notes: String(raw.notes || '').trim(),
  };
}

function inferCategoryFromText(raw) {
  const txt = `${raw.node_id || ''} ${raw.name || ''} ${raw.notes || ''}`.toLowerCase();
  if (raw.node_type === 'entrance' || /entrance|bridge|pintu|lobi|foyer/.test(txt)) return 'entrance';
  if (/\blift\b|elevator|\blif\b/.test(txt)) return 'lift';
  if (/stair|tangga/.test(txt)) return 'stairs';
  if (/toilet|tandas|washroom|restroom|\bwc\b|oku/.test(txt)) return 'toilet';
  if (/makmal|lab\b|laboratory/.test(txt)) return 'lab';
  if (/kuliah|lecture|dewan|auditorium|seminar|tutorial/.test(txt)) return 'lecture';
  if (/pejabat|office|pensyarah|staff|admin|bilik\s+mesyuarat|meeting/.test(txt)) return 'office';
  return 'facility';
}

/**
 * Copy a vertical facility pin (e.g. Lift, Stairs, Toilet) across selected floors
 * at the exact same pixel (indoor_x, indoor_y) without duplicating existing pins within 8px.
 */
export function duplicateNodeToLevels(state, sourceNode, targetLevels, config = N28A_DEFAULT_CONFIG) {
  const levels = [...new Set(targetLevels.map(Number))]
    .filter(l => l >= 1 && l <= 5 && l !== Number(sourceNode.level))
    .sort((a, b) => a - b);
  if (!levels.length) return { created: 0, skipped: 0, createdIds: [] };

  const existingIds = new Set(state.nodes.map(n => n.node_id));
  const cleanTitle = (sourceNode.name || '')
    .replace(/\(Aras\s*\d+\)/gi, '')
    .replace(/\bAras\s*\d+\b/gi, '')
    .replace(/\bL\d+\b/gi, '')
    .trim();

  let created = 0;
  let skipped = 0;
  const createdIds = [];

  for (const lvl of levels) {
    const near = state.nodes.find(
      n =>
        Number(n.level) === lvl &&
        n.category === sourceNode.category &&
        Math.hypot(n.indoor_x - sourceNode.indoor_x, n.indoor_y - sourceNode.indoor_y) <= 8
    );
    if (near) {
      skipped++;
      continue;
    }

    const nid = generateNodeId(lvl, sourceNode.category, existingIds);
    existingIds.add(nid);
    const proj = projectN28AToWgs84(sourceNode.indoor_x, sourceNode.indoor_y, config);
    const cloned = {
      ...sourceNode,
      node_id: nid,
      name: cleanTitle ? `${cleanTitle} (Aras ${lvl})` : `${NODE_CATEGORIES[sourceNode.category]?.short || 'Room'} (Aras ${lvl})`,
      room_code: sourceNode.room_code ? sourceNode.room_code.replace(/L\d+/i, `L${lvl}`) : '',
      level: lvl,
      lat: proj.lat,
      lon: proj.lon,
      tags: [...(sourceNode.tags || [])],
      is_portal: false,
      observed_date: state.session?.observed_date || sourceNode.observed_date || '',
      surveyor: state.session?.surveyor || sourceNode.surveyor || '',
    };
    state.nodes.push(cloned);
    createdIds.push(nid);
    created++;
  }

  return { created, skipped, createdIds };
}

/**
 * Merge teammate JSON payload into current survey state cleanly by node_id,
 * preferring verified entries over unverified drafts.
 */
export function mergeSurveyStates(currentState, incomingData, config = N28A_DEFAULT_CONFIG) {
  const incomingNodes = Array.isArray(incomingData)
    ? incomingData
    : Array.isArray(incomingData?.nodes)
      ? incomingData.nodes
      : [];
  const byId = new Map(currentState.nodes.map(n => [n.node_id, { ...n, tags: [...(n.tags || [])] }]));

  let added = 0;
  let updated = 0;
  let kept = 0;

  for (const raw of incomingNodes) {
    if (!raw || !raw.node_id) continue;
    const norm = normalizeNode(raw, config, currentState.session?.observed_date);
    const existing = byId.get(norm.node_id);
    if (!existing) {
      byId.set(norm.node_id, norm);
      added++;
      continue;
    }
    const curVerified = existing.verification_status === 'verified';
    const incVerified = norm.verification_status === 'verified';
    if (incVerified && !curVerified) {
      byId.set(norm.node_id, norm);
      updated++;
    } else if (!incVerified && curVerified) {
      kept++;
    } else {
      // Both same verification tier: prefer richer description/name or newer date
      const incRicher =
        (norm.description.length + norm.notes.length + norm.tags.length * 10) >=
        (existing.description.length + existing.notes.length + existing.tags.length * 10);
      if (incRicher) {
        byId.set(norm.node_id, norm);
        updated++;
      } else {
        kept++;
      }
    }
  }

  return {
    mergedNodes: [...byId.values()],
    added,
    updated,
    kept,
  };
}

/**
 * Build the clean interactive-map JSON payload ready for frontend hover tooltips
 * and team backup / sharing.
 */
export function buildN28AJsonPayload(state, config = N28A_DEFAULT_CONFIG) {
  const byFloor = {};
  for (const lvl of [1, 2, 3, 4, 5]) {
    byFloor[`Aras ${lvl}`] = state.nodes.filter(n => Number(n.level) === lvl).length;
  }
  return {
    schema: SCHEMA_VERSION,
    building_id: 'N28A',
    building_name: config?.title || 'Block N28A · Faculty of Computing',
    image_dimensions: {
      width: config?.image_width || 1152,
      height: config?.image_height || 864,
    },
    exported_at: new Date().toISOString(),
    session: { ...(state.session || {}) },
    summary: {
      total_nodes: state.nodes.length,
      verified_nodes: state.nodes.filter(n => n.verification_status === 'verified').length,
      per_floor: byFloor,
    },
    nodes: state.nodes.map(n => ({
      node_id: n.node_id,
      name: n.name,
      room_code: n.room_code || '',
      category: n.category,
      level: Number(n.level),
      floor_label: `Aras ${Number(n.level)}`,
      indoor_x: Math.round(Number(n.indoor_x) * 10) / 10,
      indoor_y: Math.round(Number(n.indoor_y) * 10) / 10,
      lat: Number(n.lat),
      lon: Number(n.lon),
      description: n.description || '',
      wheelchair_access: n.wheelchair_access || 'unknown',
      tags: Array.isArray(n.tags) ? [...n.tags] : [],
      open_hours: n.open_hours || '',
      is_portal: Boolean(n.is_portal),
      surveyor: n.surveyor || state.session?.surveyor || '',
      observed_date: n.observed_date || state.session?.observed_date || '',
      verification_status: n.verification_status || 'unverified',
      notes: n.notes || '',
    })),
  };
}

function csvEscape(val) {
  const s = val == null ? '' : String(val);
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

function formatMetadataNotes(node) {
  const metaParts = [];
  if (node.category) metaParts.push(`category=${node.category}`);
  if (node.room_code) metaParts.push(`code=${node.room_code}`);
  if (node.wheelchair_access && node.wheelchair_access !== 'unknown') {
    metaParts.push(`wheelchair=${node.wheelchair_access}`);
  }
  if (Array.isArray(node.tags) && node.tags.length > 0) {
    metaParts.push(`tags=${node.tags.join('|')}`);
  }
  if (node.open_hours) metaParts.push(`hours=${node.open_hours}`);
  if (node.surveyor) metaParts.push(`surveyor=${node.surveyor}`);

  // Keep role keywords recognizable by indoor_service.classify_indoor_node_role
  const nameLower = `${node.node_id} ${node.name}`.toLowerCase();
  if (node.category === 'lift' && !/\b(lift|elevator|lif)\b/.test(nameLower)) {
    metaParts.unshift('lift');
  } else if (node.category === 'stairs' && !/(stair|tangga)/.test(nameLower)) {
    metaParts.unshift('stairs');
  }

  const textParts = [];
  if (node.description) textParts.push(node.description);
  if (node.notes) textParts.push(node.notes);

  const metaStr = metaParts.length ? `[${metaParts.join('; ')}]` : '';
  const bodyStr = textParts.join(' — ');
  if (metaStr && bodyStr) return `${metaStr} ${bodyStr}`;
  return metaStr || bodyStr;
}

/**
 * Export 14-column Unified CSV v1.0 `nodes.csv` compatible with scripts/init_database.py
 * and app/services/indoor_service.py.
 */
export function buildNodesCsv(state) {
  const headers = [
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
  const rows = [headers.join(',')];
  const today = state.session?.observed_date || new Date().toISOString().slice(0, 10);

  for (const n of state.nodes) {
    const nodeType = n.category === 'entrance' || n.is_portal ? 'entrance' : 'level';
    const rowObj = {
      node_id: n.node_id,
      name: n.name || n.node_id,
      node_type: nodeType,
      building_id: 'N28A',
      level: Number(n.level || 1),
      lat: n.lat ?? '',
      lon: n.lon ?? '',
      indoor_x: Math.round(Number(n.indoor_x) * 10) / 10,
      indoor_y: Math.round(Number(n.indoor_y) * 10) / 10,
      source: 'field_survey',
      osm_ref: '',
      observed_date: n.observed_date || today,
      verification_status: n.verification_status || 'unverified',
      notes: formatMetadataNotes(n),
    };
    rows.push(headers.map(h => csvEscape(rowObj[h])).join(','));
  }
  return rows.join('\n') + '\n';
}

function parseCsvLine(line) {
  const cells = [];
  let cur = '';
  let inQuotes = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (inQuotes) {
      if (ch === '"' && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else if (ch === '"') {
        inQuotes = false;
      } else {
        cur += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === ',') {
      cells.push(cur);
      cur = '';
    } else {
      cur += ch;
    }
  }
  cells.push(cur);
  return cells;
}

/**
 * Parse a Unified CSV v1.0 `nodes.csv` back into structured N28A room nodes.
 */
export function parseNodesCsv(csvText, config = N28A_DEFAULT_CONFIG) {
  const lines = String(csvText || '')
    .replace(/^\uFEFF/, '')
    .split(/\r?\n/)
    .filter(l => l.trim().length > 0);
  if (lines.length < 2) return [];

  const headers = parseCsvLine(lines[0]).map(h => h.trim().toLowerCase());
  const out = [];

  for (let i = 1; i < lines.length; i++) {
    const vals = parseCsvLine(lines[i]);
    const rec = {};
    headers.forEach((h, idx) => {
      rec[h] = vals[idx] ?? '';
    });
    if (!rec.node_id) continue;
    if (rec.building_id && String(rec.building_id).trim().toUpperCase() !== 'N28A') continue;

    let rawNotes = String(rec.notes || '').trim();
    const parsedMeta = {};
    const bracketMatch = rawNotes.match(/^\[([^\]]+)\]\s*(.*)$/);
    if (bracketMatch) {
      const metaChunk = bracketMatch[1];
      rawNotes = bracketMatch[2].trim();
      for (const pair of metaChunk.split(';')) {
        const eqIdx = pair.indexOf('=');
        if (eqIdx > 0) {
          const k = pair.slice(0, eqIdx).trim().toLowerCase();
          const v = pair.slice(eqIdx + 1).trim();
          parsedMeta[k] = v;
        }
      }
    }

    let description = rawNotes;
    let notes = '';
    if (rawNotes.includes(' — ')) {
      const splitIdx = rawNotes.indexOf(' — ');
      description = rawNotes.slice(0, splitIdx).trim();
      notes = rawNotes.slice(splitIdx + 3).trim();
    }

    out.push(
      normalizeNode(
        {
          node_id: rec.node_id,
          name: rec.name,
          node_type: rec.node_type,
          level: rec.level,
          lat: rec.lat,
          lon: rec.lon,
          indoor_x: rec.indoor_x,
          indoor_y: rec.indoor_y,
          observed_date: rec.observed_date,
          verification_status: rec.verification_status,
          category: parsedMeta.category,
          room_code: parsedMeta.code || '',
          wheelchair_access: parsedMeta.wheelchair || 'unknown',
          tags: parsedMeta.tags ? parsedMeta.tags.split('|').filter(Boolean) : [],
          open_hours: parsedMeta.hours || '',
          surveyor: parsedMeta.surveyor || '',
          description,
          notes,
        },
        config
      )
    );
  }
  return out;
}

export function buildWhatsAppSummary(state) {
  const total = state.nodes.length;
  const verified = state.nodes.filter(n => n.verification_status === 'verified').length;
  const lines = [
    `Block N28A Indoor Node Survey (${state.session?.observed_date || 'today'} · ${state.session?.surveyor || 'S1'})`,
    `Total: ${total} room/facility nodes (${verified} verified)`,
  ];
  for (const lvl of [1, 2, 3, 4, 5]) {
    const flNodes = state.nodes.filter(n => Number(n.level) === lvl);
    const flVer = flNodes.filter(n => n.verification_status === 'verified').length;
    lines.push(`- Aras ${lvl}: ${flNodes.length} nodes (${flVer} verified)`);
  }
  return lines.join('\n');
}

// ============================================================================
// SVG Category Icons
// ============================================================================
function categoryIconSvg(category) {
  switch (category) {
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
    default:
      return '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="7"/><path d="M12 8v4l2.5 1.5"/></svg>';
  }
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

// ============================================================================
// Interactive Browser Application (Zero External Dependencies)
// ============================================================================
function initBrowserApp() {
  const viewportEl = document.getElementById('n28a-viewport');
  const worldEl = document.getElementById('n28a-world');
  const floorImgEl = document.getElementById('n28a-floor-img');
  const ghostLayerEl = document.getElementById('n28a-ghost-layer');
  const pinLayerEl = document.getElementById('n28a-pin-layer');
  const hoverCardEl = document.getElementById('n28a-hover-card');
  const canvasRegionEl = document.getElementById('n28a-canvas-region');
  if (!viewportEl || !worldEl || !floorImgEl || !pinLayerEl) return;

  const config =
    typeof window !== 'undefined' && window.__UTM_N28A_CONFIG__
      ? window.__UTM_N28A_CONFIG__
      : N28A_DEFAULT_CONFIG;

  let state = null;
  let hadSavedLocalDraft = false;
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || 'null');
    if (saved && Array.isArray(saved.nodes)) {
      hadSavedLocalDraft = true;
      const today = new Date().toISOString().slice(0, 10);
      state = {
        schema: SCHEMA_VERSION,
        building_id: 'N28A',
        session: {
          surveyor: saved.session?.surveyor || 'S1',
          observed_date: saved.session?.observed_date || today,
          default_status: saved.session?.default_status || 'verified',
        },
        nodes: saved.nodes.map(n => normalizeNode(n, config, today)),
      };
    }
  } catch {
    state = null;
  }
  if (!state) {
    state = createStarterState();
  }

  // UI & Viewport State
  let activeLevel = 1;
  let mode = 'select'; // 'select' | 'add' | 'preview'
  let addCategory = 'lab';
  let selectedId = null;
  let hoveredNodeId = null;
  let pinnedPreviewNodeId = null;
  let labelMode = 'all'; // 'all' | 'hover' | 'off'
  let showGhosts = true;
  let dirScope = 'floor'; // 'floor' | 'all'
  let dirSearch = '';
  let dirCatFilter = 'all';

  // Pan & Zoom Transform
  let scale = 0.72;
  let tx = 40;
  let ty = 40;
  const MIN_SCALE = 0.25;
  const MAX_SCALE = 4.5;

  // Undo / Redo Stack
  const undoStack = [];
  const redoStack = [];
  const MAX_HISTORY = 40;
  let lastEditHistoryTime = 0;

  let toastTimer = null;

  function cloneStateSnapshot() {
    return JSON.stringify(state);
  }

  function pushUndo(coalesceKey = null) {
    const now = Date.now();
    if (coalesceKey && now - lastEditHistoryTime < 900 && undoStack.length > 0) {
      return;
    }
    lastEditHistoryTime = coalesceKey ? now : 0;
    undoStack.push(cloneStateSnapshot());
    if (undoStack.length > MAX_HISTORY) undoStack.shift();
    redoStack.length = 0;
    updateHistoryButtons();
  }

  function updateHistoryButtons() {
    const undoBtn = document.getElementById('btn-n28a-undo');
    const redoBtn = document.getElementById('btn-n28a-redo');
    if (undoBtn) undoBtn.disabled = undoStack.length === 0;
    if (redoBtn) redoBtn.disabled = redoStack.length === 0;
  }

  function doUndo() {
    if (!undoStack.length) return;
    redoStack.push(cloneStateSnapshot());
    state = JSON.parse(undoStack.pop());
    if (selectedId && !state.nodes.some(n => n.node_id === selectedId)) {
      selectedId = null;
    }
    saveState();
    updateHistoryButtons();
    renderAll();
    showToast('Undid last change');
  }

  function doRedo() {
    if (!redoStack.length) return;
    undoStack.push(cloneStateSnapshot());
    state = JSON.parse(redoStack.pop());
    if (selectedId && !state.nodes.some(n => n.node_id === selectedId)) {
      selectedId = null;
    }
    saveState();
    updateHistoryButtons();
    renderAll();
    showToast('Redid change');
  }

  function saveState() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
      const pill = document.getElementById('n28a-autosave');
      if (pill) {
        const hhmm = new Date().toTimeString().slice(0, 5);
        pill.textContent = `Saved ${hhmm}`;
      }
    } catch {
      // Ignore private-mode storage limits
    }
  }

  function showToast(msg) {
    const el = document.getElementById('n28a-toast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.hidden = true;
    }, 3200);
  }

  function getActiveFloor() {
    return config.floors.find(f => Number(f.level) === Number(activeLevel)) || config.floors[0];
  }

  function getNodeById(id) {
    return state.nodes.find(n => n.node_id === id) || null;
  }

  // ---- Transform & Coordinate Helpers ----
  function applyWorldTransform() {
    const inv = Math.max(0.52, Math.min(1.22, 1 / scale));
    worldEl.style.transform = `translate3d(${tx}px, ${ty}px, 0) scale(${scale})`;
    worldEl.style.setProperty('--inv-scale', String(inv));
    if (hoveredNodeId) {
      const n = getNodeById(hoveredNodeId);
      if (n && Number(n.level) === Number(activeLevel)) {
        positionHoverCard(n);
      } else {
        hideHoverCard();
      }
    }
  }

  function fitFloorplan() {
    const rect = viewportEl.getBoundingClientRect();
    const floor = getActiveFloor();
    if (!rect.width || !rect.height || !floor) return;
    const padX = rect.width < 640 ? 28 : 96;
    const padY = rect.width < 640 ? 64 : 84;
    const availW = Math.max(120, rect.width - padX);
    const availH = Math.max(120, rect.height - padY);
    scale = Math.max(MIN_SCALE, Math.min(2.0, Math.min(availW / floor.width, availH / floor.height)));
    tx = Math.round((rect.width - floor.width * scale) / 2);
    ty = Math.round((rect.height - floor.height * scale) / 2);
    applyWorldTransform();
  }

  function zoomAt(factor, clientX = null, clientY = null) {
    const rect = viewportEl.getBoundingClientRect();
    const cx = clientX != null ? clientX - rect.left : rect.width / 2;
    const cy = clientY != null ? clientY - rect.top : rect.height / 2;
    const nextScale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, scale * factor));
    const ratio = nextScale / scale;
    tx = cx - (cx - tx) * ratio;
    ty = cy - (cy - ty) * ratio;
    scale = nextScale;
    applyWorldTransform();
  }

  function panToNode(node) {
    if (!node) return;
    const rect = viewportEl.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    if (scale < 0.75) scale = 1.05;
    tx = Math.round(rect.width / 2 - node.indoor_x * scale);
    ty = Math.round(rect.height / 2 - node.indoor_y * scale);
    applyWorldTransform();
  }

  function clientToImageCoords(clientX, clientY) {
    const rect = viewportEl.getBoundingClientRect();
    const x = (clientX - rect.left - tx) / scale;
    const y = (clientY - rect.top - ty) / scale;
    return { x, y };
  }

  // ---- Interactive Room Hover Card ----
  function renderHoverCardContent(node) {
    const cat = NODE_CATEGORIES[node.category] || NODE_CATEGORIES.facility;
    const wc = WHEELCHAIR_LABELS[node.wheelchair_access || 'unknown'] || WHEELCHAIR_LABELS.unknown;
    hoverCardEl.style.setProperty('--card-accent', cat.color);

    const tagsHtml = (node.tags || [])
      .map(t => `<span class="n28a-hc-badge">${escapeHtml(t)}</span>`)
      .join('');
    const wcHtml =
      node.wheelchair_access && node.wheelchair_access !== 'unknown'
        ? `<span class="n28a-hc-badge ${wc.cls}">${escapeHtml(wc.label)}</span>`
        : '';

    hoverCardEl.innerHTML = `
      <div class="n28a-hc-top">
        <span class="n28a-hc-cat">${escapeHtml(cat.label)}</span>
        ${node.room_code ? `<span class="n28a-hc-code">${escapeHtml(node.room_code)}</span>` : ''}
      </div>
      <div class="n28a-hc-name">${escapeHtml(node.name || node.node_id)}</div>
      <div class="n28a-hc-floor">Block N28A · Aras ${Number(node.level)}${node.verification_status === 'verified' ? ' · Verified' : ' · Draft'}</div>
      ${node.description ? `<div class="n28a-hc-desc">${escapeHtml(node.description)}</div>` : ''}
      ${wcHtml || tagsHtml ? `<div class="n28a-hc-meta">${wcHtml}${tagsHtml}</div>` : ''}
      ${node.open_hours ? `<div class="n28a-hc-hours">Hours: ${escapeHtml(node.open_hours)}</div>` : ''}
    `;
  }

  function positionHoverCard(node) {
    if (!hoverCardEl || !canvasRegionEl || !node) return;
    const regionRect = canvasRegionEl.getBoundingClientRect();
    const pinX = tx + node.indoor_x * scale;
    const pinY = ty + node.indoor_y * scale;
    const cardW = hoverCardEl.offsetWidth || 270;
    const cardH = hoverCardEl.offsetHeight || 110;

    let left = pinX - cardW / 2;
    left = Math.max(12, Math.min(regionRect.width - cardW - 12, left));

    let top = pinY - cardH - 22;
    if (top < 12) {
      top = Math.min(regionRect.height - cardH - 12, pinY + 24);
    }
    hoverCardEl.style.transform = `translate3d(${Math.round(left)}px, ${Math.round(top)}px, 0)`;
  }

  function showHoverCard(node, { pinned = false } = {}) {
    if (!node || !hoverCardEl) return;
    hoveredNodeId = node.node_id;
    if (pinned) pinnedPreviewNodeId = node.node_id;
    renderHoverCardContent(node);
    hoverCardEl.hidden = false;
    hoverCardEl.classList.toggle('is-interactive', pinned);
    positionHoverCard(node);
  }

  function hideHoverCard({ force = false } = {}) {
    if (!force && pinnedPreviewNodeId && mode === 'preview') return;
    hoveredNodeId = null;
    if (force) pinnedPreviewNodeId = null;
    if (hoverCardEl) hoverCardEl.hidden = true;
  }

  // ---- Mode, Floor & Header Updates ----
  function updateCanvasBadge(cursorX = null, cursorY = null) {
    const floor = getActiveFloor();
    const floorCount = state.nodes.filter(n => Number(n.level) === Number(activeLevel)).length;
    const titleEl = document.getElementById('n28a-canvas-title');
    const metaEl = document.getElementById('n28a-canvas-meta');
    if (titleEl) titleEl.textContent = `Block N28A · ${floor.label}`;
    if (metaEl) {
      const xyText =
        cursorX != null && cursorY != null ? `x=${cursorX}, y=${cursorY}` : `${floor.width} × ${floor.height} px`;
      metaEl.textContent = `${xyText} · ${floorCount} node${floorCount === 1 ? '' : 's'}`;
    }
  }

  function setMode(nextMode) {
    mode = nextMode;
    hideHoverCard({ force: true });
    document.querySelectorAll('.n28a-mode-btn').forEach(btn => {
      const active = btn.dataset.mode === mode;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });

    viewportEl.classList.toggle('is-adding', mode === 'add');
    viewportEl.classList.toggle('is-preview', mode === 'preview');

    const presetBar = document.getElementById('n28a-preset-bar');
    if (presetBar) presetBar.hidden = mode === 'preview';

    const previewBanner = document.getElementById('n28a-preview-banner');
    if (previewBanner) previewBanner.hidden = mode !== 'preview';

    const hintEl = document.getElementById('n28a-mode-hint');
    if (hintEl) {
      if (mode === 'select') {
        hintEl.textContent =
          'Click any pin to edit its room name and details, or drag a pin directly to refine its floorplan position.';
      } else if (mode === 'add') {
        const cat = NODE_CATEGORIES[addCategory] || NODE_CATEGORIES.lab;
        hintEl.textContent = `Tap anywhere on Aras ${activeLevel} to place a "${cat.label}" pin and immediately name the room.`;
      } else {
        hintEl.textContent =
          'Hover Preview active — hover (or tap on mobile) any pin to test what users will see after clicking Block N28A.';
      }
    }

    renderPins();
  }

  function setAddCategory(catKey) {
    if (!NODE_CATEGORIES[catKey]) return;
    addCategory = catKey;
    document.querySelectorAll('.n28a-cat-chip').forEach(btn => {
      const active = btn.dataset.cat === addCategory;
      btn.classList.toggle('is-active', active);
      btn.setAttribute('aria-pressed', String(active));
    });
    if (mode !== 'add') {
      setMode('add');
    } else {
      const hintEl = document.getElementById('n28a-mode-hint');
      if (hintEl) {
        hintEl.textContent = `Tap anywhere on Aras ${activeLevel} to place a "${NODE_CATEGORIES[addCategory].label}" pin and immediately name the room.`;
      }
    }
  }

  function switchFloor(level, { refit = false } = {}) {
    const lvl = Number(level);
    if (!config.floors.some(f => Number(f.level) === lvl)) return;
    activeLevel = lvl;
    hideHoverCard({ force: true });
    const floor = getActiveFloor();
    floorImgEl.src = floor.image_url;
    floorImgEl.alt = `Block N28A ${floor.label} architectural floorplan`;
    if (selectedId) {
      const cur = getNodeById(selectedId);
      if (cur && Number(cur.level) !== activeLevel) {
        selectedId = null;
      }
    }
    if (mode === 'add') setMode('add');
    renderAll();
    if (refit) {
      requestAnimationFrame(fitFloorplan);
    }
  }

  // ---- Node CRUD ----
  function placeNewNodeAt(x, y) {
    pushUndo();
    const existingIds = new Set(state.nodes.map(n => n.node_id));
    const nid = generateNodeId(activeLevel, addCategory, existingIds);
    const proj = projectN28AToWgs84(x, y, config);

    const newNode = {
      node_id: nid,
      name: '',
      room_code: '',
      category: addCategory,
      level: Number(activeLevel),
      indoor_x: x,
      indoor_y: y,
      lat: proj.lat,
      lon: proj.lon,
      description: '',
      wheelchair_access: 'unknown',
      tags: [],
      open_hours: '',
      is_portal: addCategory === 'entrance',
      surveyor: state.session.surveyor || 'S1',
      observed_date: state.session.observed_date || new Date().toISOString().slice(0, 10),
      verification_status: state.session.default_status || 'verified',
      notes: '',
    };

    state.nodes.push(newNode);
    selectedId = nid;
    saveState();
    renderAll();
    openMobileSheetIfCollapsed();

    // Auto-focus the Room Name box so surveyor can type immediately (e.g. "Makmal Pengajaran 2")
    requestAnimationFrame(() => {
      const nameInput = document.getElementById('ed-name');
      if (nameInput) {
        nameInput.focus();
        nameInput.select();
      }
    });
    showToast(`Dropped pin on Aras ${activeLevel} (${x}, ${y}) — type room name`);
  }

  function duplicateSelectedNearby() {
    const src = getNodeById(selectedId);
    if (!src) return;
    pushUndo();
    const existingIds = new Set(state.nodes.map(n => n.node_id));
    const nid = generateNodeId(src.level, src.category, existingIds);
    const floor = getActiveFloor();
    const nx = Math.min(floor.width - 16, Math.round(src.indoor_x + 32));
    const ny = Math.min(floor.height - 16, Math.round(src.indoor_y));
    const proj = projectN28AToWgs84(nx, ny, config);

    const copy = {
      ...src,
      node_id: nid,
      name: src.name ? `${src.name} (copy)` : '',
      room_code: '',
      indoor_x: nx,
      indoor_y: ny,
      lat: proj.lat,
      lon: proj.lon,
      tags: [...(src.tags || [])],
      is_portal: false,
      observed_date: state.session.observed_date || src.observed_date,
    };
    state.nodes.push(copy);
    selectedId = nid;
    saveState();
    renderAll();
    requestAnimationFrame(() => {
      const nameInput = document.getElementById('ed-name');
      if (nameInput) {
        nameInput.focus();
        nameInput.select();
      }
    });
    showToast(`Duplicated nearby as ${nid}`);
  }

  function deleteNode(nodeId) {
    const target = getNodeById(nodeId);
    if (!target) return;
    pushUndo();
    state.nodes = state.nodes.filter(n => n.node_id !== nodeId);
    if (selectedId === nodeId) selectedId = null;
    hideHoverCard({ force: true });
    saveState();
    renderAll();
    showToast(`Deleted "${target.name || target.node_id}" (Ctrl+Z to undo)`);
  }

  function openMobileSheetIfCollapsed() {
    const aside = document.getElementById('n28a-aside');
    const toggle = document.getElementById('n28a-sheet-toggle');
    if (aside && aside.classList.contains('is-collapsed')) {
      aside.classList.remove('is-collapsed');
      toggle?.setAttribute('aria-expanded', 'true');
    }
  }

  // ---- Canvas Pin & Ghost Rendering ----
  function renderGhosts() {
    ghostLayerEl.innerHTML = '';
    if (!showGhosts || mode === 'preview') return;

    const adj = state.nodes.filter(
      n =>
        Math.abs(Number(n.level) - Number(activeLevel)) === 1 &&
        VERTICAL_GHOST_CATEGORIES.has(n.category)
    );
    for (const gn of adj) {
      const el = document.createElement('div');
      el.className = 'n28a-ghost-pin';
      el.style.left = `${gn.indoor_x}px`;
      el.style.top = `${gn.indoor_y}px`;
      el.textContent = `L${gn.level}`;
      el.title = `Aras ${gn.level}: ${gn.name || gn.node_id}`;
      ghostLayerEl.append(el);
    }
  }

  function updatePinLabelInPlace(node) {
    const anchor = pinLayerEl.querySelector(`[data-node-id="${CSS.escape(node.node_id)}"]`);
    if (!anchor) return;
    const tag = anchor.querySelector('.n28a-pin-tag');
    if (tag) {
      tag.textContent = node.room_code
        ? `${node.room_code} · ${node.name || node.node_id}`
        : node.name || node.node_id;
    }
    const btn = anchor.querySelector('.n28a-pin');
    if (btn) {
      btn.setAttribute('aria-label', `${node.name || node.node_id} (Aras ${node.level})`);
    }
  }

  function renderPins() {
    pinLayerEl.innerHTML = '';
    renderGhosts();

    const floorNodes = state.nodes.filter(n => Number(n.level) === Number(activeLevel));
    const showPersistentLabels = mode !== 'preview' && labelMode === 'all';

    for (const node of floorNodes) {
      const cat = NODE_CATEGORIES[node.category] || NODE_CATEGORIES.facility;
      const isSel = mode !== 'preview' && selectedId === node.node_id;

      const anchor = document.createElement('div');
      anchor.className = [
        'n28a-pin-anchor',
        isSel ? 'is-selected' : '',
        node.verification_status !== 'verified' ? 'is-unverified' : '',
      ]
        .filter(Boolean)
        .join(' ');
      anchor.dataset.nodeId = node.node_id;
      anchor.style.left = `${node.indoor_x}px`;
      anchor.style.top = `${node.indoor_y}px`;

      const pinBtn = document.createElement('button');
      pinBtn.type = 'button';
      pinBtn.className = 'n28a-pin';
      pinBtn.style.setProperty('--pin-color', cat.color);
      pinBtn.style.setProperty('--pin-bg', cat.bg);
      pinBtn.setAttribute('aria-label', `${node.name || node.node_id} (Aras ${node.level})`);
      pinBtn.innerHTML = categoryIconSvg(node.category);

      anchor.append(pinBtn);

      if (showPersistentLabels || isSel) {
        const tag = document.createElement('span');
        tag.className = 'n28a-pin-tag';
        tag.textContent = node.room_code
          ? `${node.room_code} · ${node.name || node.node_id}`
          : node.name || node.node_id;
        anchor.append(tag);
      }

      // Hover card preview on mouse hover & keyboard focus
      pinBtn.addEventListener('pointerenter', evt => {
        if (evt.pointerType === 'touch') return;
        if (mode === 'preview' || labelMode !== 'off') {
          anchor.classList.add('is-hovered');
          showHoverCard(node);
        }
      });
      pinBtn.addEventListener('pointerleave', () => {
        anchor.classList.remove('is-hovered');
        hideHoverCard();
      });
      pinBtn.addEventListener('focus', () => {
        if (mode === 'preview') showHoverCard(node);
      });
      pinBtn.addEventListener('blur', () => {
        if (mode === 'preview' && pinnedPreviewNodeId !== node.node_id) {
          hideHoverCard();
        }
      });

      // Pin select & drag-to-move pointer handling
      pinBtn.addEventListener('pointerdown', evt => {
        if (evt.button !== 0 && evt.pointerType === 'mouse') return;
        evt.stopPropagation();

        if (mode === 'preview') {
          showHoverCard(node, { pinned: true });
          return;
        }

        const startClientX = evt.clientX;
        const startClientY = evt.clientY;
        const origX = node.indoor_x;
        const origY = node.indoor_y;
        const floor = getActiveFloor();
        let dragging = false;
        let snapshotTaken = false;

        try {
          pinBtn.setPointerCapture(evt.pointerId);
        } catch {
          // Ignore capture failures
        }

        const onMove = moveEvt => {
          const dxScreen = moveEvt.clientX - startClientX;
          const dyScreen = moveEvt.clientY - startClientY;
          if (!dragging && Math.hypot(dxScreen, dyScreen) > 5) {
            if (mode !== 'select') return;
            dragging = true;
            hideHoverCard({ force: true });
            if (!snapshotTaken) {
              pushUndo();
              snapshotTaken = true;
            }
          }
          if (!dragging) return;
          const nx = Math.max(0, Math.min(floor.width, Math.round(origX + dxScreen / scale)));
          const ny = Math.max(0, Math.min(floor.height, Math.round(origY + dyScreen / scale)));
          node.indoor_x = nx;
          node.indoor_y = ny;
          anchor.style.left = `${nx}px`;
          anchor.style.top = `${ny}px`;
          updateCanvasBadge(nx, ny);
        };

        const onUp = () => {
          pinBtn.removeEventListener('pointermove', onMove);
          pinBtn.removeEventListener('pointerup', onUp);
          pinBtn.removeEventListener('pointercancel', onUp);

          if (dragging) {
            if (!node.is_portal) {
              const proj = projectN28AToWgs84(node.indoor_x, node.indoor_y, config);
              node.lat = proj.lat;
              node.lon = proj.lon;
            }
            selectedId = node.node_id;
            saveState();
            renderAll();
            showToast(`Moved "${node.name || node.node_id}" to (${node.indoor_x}, ${node.indoor_y})`);
          } else {
            selectedId = node.node_id;
            renderEditor();
            renderPins();
            openMobileSheetIfCollapsed();
          }
        };

        pinBtn.addEventListener('pointermove', onMove);
        pinBtn.addEventListener('pointerup', onUp);
        pinBtn.addEventListener('pointercancel', onUp);
      });

      pinLayerEl.append(anchor);
    }
  }

  // ---- Static / Chrome Renderers ----
  function renderCategoryChips() {
    const host = document.getElementById('n28a-category-chips');
    if (!host) return;
    host.innerHTML = '';
    for (const [key, meta] of Object.entries(NODE_CATEGORIES)) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `n28a-cat-chip ${key === addCategory ? 'is-active' : ''}`;
      btn.dataset.cat = key;
      btn.setAttribute('aria-pressed', String(key === addCategory));
      btn.innerHTML = `<span class="n28a-cat-dot" style="background:${meta.color}"></span><span>${escapeHtml(meta.label)}</span>`;
      btn.addEventListener('click', () => setAddCategory(key));
      host.append(btn);
    }
  }

  function renderLegend() {
    const host = document.getElementById('n28a-legend-grid');
    if (!host) return;
    host.innerHTML = '';
    for (const meta of Object.values(NODE_CATEGORIES)) {
      const item = document.createElement('div');
      item.className = 'n28a-legend-item';
      item.innerHTML = `<span class="n28a-legend-dot" style="background:${meta.color}"></span><span>${escapeHtml(meta.short)}</span>`;
      host.append(item);
    }
  }

  function renderFloorRailAndStats() {
    const railHost = document.getElementById('n28a-floor-rail-list');
    const miniHost = document.getElementById('n28a-floor-summary-chips');

    const countsByLevel = new Map([1, 2, 3, 4, 5].map(l => [l, 0]));
    for (const n of state.nodes) {
      const l = Number(n.level) || 1;
      countsByLevel.set(l, (countsByLevel.get(l) || 0) + 1);
    }

    if (railHost) {
      railHost.innerHTML = '';
      const sorted = [...config.floors].sort((a, b) => b.level - a.level);
      for (const fl of sorted) {
        const cnt = countsByLevel.get(fl.level) || 0;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'indoor-floor-btn';
        btn.setAttribute('aria-pressed', String(fl.level === Number(activeLevel)));
        btn.title = `Block N28A · ${fl.label} (${cnt} nodes)`;
        btn.setAttribute('aria-label', `Block N28A ${fl.label}, ${cnt} nodes`);

        const num = document.createElement('span');
        num.textContent = String(fl.level);
        btn.append(num);

        if (cnt > 0) {
          const pill = document.createElement('span');
          pill.className = 'n28a-floor-count';
          pill.textContent = String(cnt);
          btn.append(pill);
        }

        btn.addEventListener('click', () => switchFloor(fl.level));
        railHost.append(btn);
      }
    }

    if (miniHost) {
      miniHost.innerHTML = '';
      for (const lvl of [1, 2, 3, 4, 5]) {
        const cnt = countsByLevel.get(lvl) || 0;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'n28a-floor-mini';
        btn.setAttribute('aria-pressed', String(lvl === Number(activeLevel)));
        btn.innerHTML = `L${lvl} <span>(${cnt})</span>`;
        btn.addEventListener('click', () => switchFloor(lvl));
        miniHost.append(btn);
      }
    }

    const total = state.nodes.length;
    const verified = state.nodes.filter(n => n.verification_status === 'verified').length;
    const activeCount = countsByLevel.get(Number(activeLevel)) || 0;
    const pct = total > 0 ? Math.round((verified / total) * 100) : 0;

    const floorStatEl = document.getElementById('n28a-floor-stat');
    const totalStatEl = document.getElementById('n28a-total-stat');
    const fillEl = document.getElementById('n28a-progress-fill');
    if (floorStatEl) {
      floorStatEl.textContent = `Aras ${activeLevel}: ${activeCount} node${activeCount === 1 ? '' : 's'}`;
    }
    if (totalStatEl) {
      totalStatEl.textContent = `All 5 floors: ${total} · ${verified} verified`;
    }
    if (fillEl) {
      fillEl.style.width = `${pct}%`;
    }

    const sheetLbl = document.getElementById('n28a-sheet-label');
    if (sheetLbl) {
      const selNode = getNodeById(selectedId);
      sheetLbl.textContent = selNode
        ? `Editing: ${selNode.name || selNode.node_id}`
        : `N28A Aras ${activeLevel} (${activeCount} nodes)`;
    }

    updateCanvasBadge();
  }

  // ---- Left Sidebar Editor / Directory ----
  function renderDirectory(host) {
    const card = document.createElement('section');
    card.className = 'n28a-card';

    const scopeLabel = dirScope === 'floor' ? `Aras ${activeLevel} nodes` : 'All N28A nodes (Aras 1–5)';
    const baseList =
      dirScope === 'floor'
        ? state.nodes.filter(n => Number(n.level) === Number(activeLevel))
        : [...state.nodes];

    const query = dirSearch.trim().toLowerCase();
    const filtered = baseList
      .filter(n => {
        if (dirCatFilter !== 'all' && n.category !== dirCatFilter) return false;
        if (!query) return true;
        const hay = `${n.name} ${n.room_code} ${n.node_id} ${n.description} ${n.notes} ${(n.tags || []).join(' ')}`.toLowerCase();
        return hay.includes(query);
      })
      .sort((a, b) => Number(a.level) - Number(b.level) || (a.name || a.node_id).localeCompare(b.name || b.node_id));

    const catOptions = [
      `<option value="all"${dirCatFilter === 'all' ? ' selected' : ''}>All categories</option>`,
      ...Object.entries(NODE_CATEGORIES).map(
        ([k, v]) => `<option value="${k}"${dirCatFilter === k ? ' selected' : ''}>${escapeHtml(v.label)}</option>`
      ),
    ].join('');

    card.innerHTML = `
      <div class="n28a-card-head">
        <h2>${escapeHtml(scopeLabel)}</h2>
        <span class="n28a-pill">${filtered.length} shown</span>
      </div>
      <div class="n28a-dir-controls">
        <div class="n28a-scope-tabs" role="group" aria-label="List scope">
          <button type="button" class="n28a-scope-btn" data-scope="floor" aria-pressed="${dirScope === 'floor'}">This floor (Aras ${activeLevel})</button>
          <button type="button" class="n28a-scope-btn" data-scope="all" aria-pressed="${dirScope === 'all'}">All 5 floors (${state.nodes.length})</button>
        </div>
        <div class="n28a-grid-2">
          <div class="n-field" style="margin-bottom:0">
            <label for="dir-search" class="skip-link" style="position:static;display:none">Search rooms</label>
            <input id="dir-search" type="search" placeholder="Search Makmal, OKU, Lift…" value="${escapeHtml(dirSearch)}">
          </div>
          <div class="n-field" style="margin-bottom:0">
            <select id="dir-cat-filter" aria-label="Filter by category">${catOptions}</select>
          </div>
        </div>
      </div>
    `;

    const list = document.createElement('ul');
    list.className = 'n28a-dir-list';

    if (!filtered.length) {
      const empty = document.createElement('li');
      empty.className = 'n28a-dir-empty';
      empty.textContent =
        baseList.length === 0
          ? `No rooms placed on Aras ${activeLevel} yet. Tap "2. + Add Node" above, then tap any room on the floorplan.`
          : 'No nodes match your current search/filter.';
      list.append(empty);
    } else {
      for (const n of filtered) {
        const cat = NODE_CATEGORIES[n.category] || NODE_CATEGORIES.facility;
        const li = document.createElement('li');
        li.className = 'n28a-dir-item';
        li.tabIndex = 0;
        li.innerHTML = `
          <div class="n28a-dir-main">
            <div class="n28a-dir-title">
              <span class="n28a-cat-dot" style="background:${cat.color}"></span>
              <span class="name-text">${escapeHtml(n.name || '(Unnamed node)')}</span>
            </div>
            <span class="n28a-dir-sub">Aras ${Number(n.level)} · ${escapeHtml(cat.short)}${n.room_code ? ` · ${escapeHtml(n.room_code)}` : ''} · (${n.indoor_x}, ${n.indoor_y})</span>
          </div>
          <span class="n28a-pill ${n.verification_status === 'verified' ? 'is-verified' : 'is-draft'}">${n.verification_status === 'verified' ? 'Verified' : 'Draft'}</span>
        `;
        const openNode = () => {
          if (Number(n.level) !== Number(activeLevel)) {
            activeLevel = Number(n.level);
            const fl = getActiveFloor();
            floorImgEl.src = fl.image_url;
          }
          selectedId = n.node_id;
          if (mode === 'preview') setMode('select');
          renderAll();
          panToNode(n);
        };
        li.addEventListener('click', openNode);
        li.addEventListener('keydown', evt => {
          if (evt.key === 'Enter' || evt.key === ' ') {
            evt.preventDefault();
            openNode();
          }
        });
        list.append(li);
      }
    }

    card.append(list);
    host.append(card);

    card.querySelectorAll('.n28a-scope-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        dirScope = btn.dataset.scope;
        renderEditor();
      });
    });
    const searchEl = card.querySelector('#dir-search');
    searchEl?.addEventListener('input', ev => {
      dirSearch = ev.target.value;
      const pos = ev.target.selectionStart;
      renderEditor();
      const refreshed = document.getElementById('dir-search');
      if (refreshed) {
        refreshed.focus();
        if (pos != null) refreshed.setSelectionRange(pos, pos);
      }
    });
    card.querySelector('#dir-cat-filter')?.addEventListener('change', ev => {
      dirCatFilter = ev.target.value;
      renderEditor();
    });
  }

  function renderNodeEditor(host, node) {
    const cat = NODE_CATEGORIES[node.category] || NODE_CATEGORIES.facility;
    const catOpts = Object.entries(NODE_CATEGORIES)
      .map(
        ([k, v]) =>
          `<option value="${k}"${node.category === k ? ' selected' : ''}>${escapeHtml(v.label)}</option>`
      )
      .join('');
    const floorOpts = [1, 2, 3, 4, 5]
      .map(l => `<option value="${l}"${Number(node.level) === l ? ' selected' : ''}>Aras ${l}</option>`)
      .join('');
    const wcOpts = [
      ['unknown', 'Not checked yet'],
      ['yes', 'Yes — Step-free / accessible'],
      ['partial', 'Partial — Ramp or assistance'],
      ['no', 'No — Steps / narrow doorway'],
    ]
      .map(
        ([v, lbl]) =>
          `<option value="${v}"${(node.wheelchair_access || 'unknown') === v ? ' selected' : ''}>${lbl}</option>`
      )
      .join('');

    const tagButtonsHtml = ACCESSIBILITY_TAGS.map(tag => {
      const pressed = (node.tags || []).includes(tag);
      return `<button type="button" class="n28a-tag-btn" data-tag="${escapeHtml(tag)}" aria-pressed="${pressed}">${escapeHtml(tag)}</button>`;
    }).join('');

    const cloneFloorChecks = [1, 2, 3, 4, 5]
      .filter(l => l !== Number(node.level))
      .map(
        l =>
          `<label class="n28a-clone-pill"><input type="checkbox" class="ed-clone-lvl" value="${l}" checked> L${l}</label>`
      )
      .join('');

    const card = document.createElement('section');
    card.className = 'n28a-card';
    card.innerHTML = `
      <div class="n28a-card-head">
        <h2>Edit Room Node</h2>
        <div style="display:flex;align-items:center;gap:6px;">
          <span class="n28a-pill ${node.verification_status === 'verified' ? 'is-verified' : 'is-draft'}" id="ed-status-pill">${node.verification_status === 'verified' ? 'Verified' : 'Draft'}</span>
          <button type="button" class="n-btn n-btn-sm n-btn-outline" id="btn-ed-back" style="flex:0 0 auto;">← List</button>
        </div>
      </div>

      <div class="n-field n-field-primary">
        <label for="ed-name">Room / facility name (shown on hover)</label>
        <input id="ed-name" type="text" placeholder="${escapeHtml(cat.placeholder)}" value="${escapeHtml(node.name)}" autocomplete="off">
      </div>

      <div class="n28a-grid-2">
        <div class="n-field">
          <label for="ed-code">Room code / short tag</label>
          <input id="ed-code" type="text" placeholder="e.g. MP2 or N28A-204" value="${escapeHtml(node.room_code || '')}" autocomplete="off">
        </div>
        <div class="n-field">
          <label for="ed-cat">Category</label>
          <select id="ed-cat">${catOpts}</select>
        </div>
      </div>

      <div class="n28a-grid-2">
        <div class="n-field">
          <label for="ed-level">Floor</label>
          <select id="ed-level">${floorOpts}</select>
        </div>
        <div class="n-field">
          <label for="ed-verified">Survey status</label>
          <select id="ed-verified">
            <option value="verified"${node.verification_status === 'verified' ? ' selected' : ''}>Verified on site</option>
            <option value="unverified"${node.verification_status !== 'verified' ? ' selected' : ''}>Draft / unverified</option>
          </select>
        </div>
      </div>

      <div class="n-field">
        <label for="ed-desc">Hover description (optional details for visitors)</label>
        <textarea id="ed-desc" rows="2" placeholder="e.g. Teaching computer lab with double doors, near main lift lobby.">${escapeHtml(node.description || '')}</textarea>
      </div>

      <div class="n28a-grid-2">
        <div class="n-field">
          <label for="ed-wc">Wheelchair access</label>
          <select id="ed-wc">${wcOpts}</select>
        </div>
        <div class="n-field">
          <label for="ed-hours">Open hours (optional)</label>
          <input id="ed-hours" type="text" placeholder="e.g. 08:00-17:00" value="${escapeHtml(node.open_hours || '')}">
        </div>
      </div>

      <div class="n-field">
        <label>Quick accessibility tags</label>
        <div class="n28a-tag-picker">${tagButtonsHtml}</div>
      </div>

      <div class="n28a-btn-pair" style="margin-top:10px;">
        <button type="button" class="n-btn n-btn-positive" id="btn-ed-verify-next">Verify &amp; Add Next +</button>
        <button type="button" class="n-btn n-btn-outline" id="btn-ed-dup-near" style="flex:0 0 auto;" title="Clone 32px beside this pin for adjacent rooms">Duplicate</button>
      </div>

      <details class="n28a-clone-box">
        <summary>Copy this pin to other floors (for lifts, stairs &amp; toilets)</summary>
        <p class="n-help" style="margin-top:6px;">Places matching pins at exact pixel <code>(${node.indoor_x}, ${node.indoor_y})</code> on selected floors.</p>
        <div class="n28a-clone-floors">${cloneFloorChecks}</div>
        <button type="button" class="n-btn n-btn-sm n-btn-outline" id="btn-ed-clone-floors" style="width:100%;">Copy Pin to Selected Floors</button>
      </details>

      <details class="n28a-tech-details">
        <summary>Coordinates, Node ID &amp; extra field notes</summary>
        <div class="n-field">
          <label for="ed-id">Node ID</label>
          <input id="ed-id" type="text" value="${escapeHtml(node.node_id)}">
        </div>
        <div class="n28a-grid-2">
          <div class="n-field">
            <label for="ed-x">Floorplan X (0–1152)</label>
            <input id="ed-x" type="number" min="0" max="1152" step="1" value="${Math.round(node.indoor_x)}">
          </div>
          <div class="n-field">
            <label for="ed-y">Floorplan Y (0–864)</label>
            <input id="ed-y" type="number" min="0" max="864" step="1" value="${Math.round(node.indoor_y)}">
          </div>
        </div>
        <p class="n-help">Auto-calibrated WGS84: <code>${Number(node.lat).toFixed(6)}, ${Number(node.lon).toFixed(6)}</code></p>
        <label class="n28a-check-row">
          <input id="ed-portal" type="checkbox"${node.is_portal ? ' checked' : ''}>
          <span>Shared outdoor/indoor building entrance or bridge portal</span>
        </label>
        <div class="n-field">
          <label for="ed-notes">Extra surveyor notes (internal)</label>
          <textarea id="ed-notes" rows="2" placeholder="e.g. Signboard wording, door width, renovation note">${escapeHtml(node.notes || '')}</textarea>
        </div>
      </details>

      <div class="n28a-btn-pair" style="margin-top:10px;">
        <button type="button" class="n-btn n-btn-outline" id="btn-ed-preview">Preview Hover Card</button>
        <button type="button" class="n-btn n-btn-danger" id="btn-ed-delete" style="flex:0 0 auto;">Delete</button>
      </div>
    `;

    host.append(card);

    // Bind live text inputs without re-rendering DOM (keeps cursor & mobile keyboard steady!)
    const bindText = (sel, key, { updateLabel = false } = {}) => {
      card.querySelector(sel)?.addEventListener('input', ev => {
        pushUndo(`text:${node.node_id}:${key}`);
        node[key] = ev.target.value;
        saveState();
        if (updateLabel) {
          updatePinLabelInPlace(node);
          const sheetLbl = document.getElementById('n28a-sheet-label');
          if (sheetLbl) sheetLbl.textContent = `Editing: ${node.name || node.node_id}`;
        }
      });
    };

    bindText('#ed-name', 'name', { updateLabel: true });
    bindText('#ed-code', 'room_code', { updateLabel: true });
    bindText('#ed-desc', 'description');
    bindText('#ed-hours', 'open_hours');
    bindText('#ed-notes', 'notes');

    // Enter key on Room Name quickly triggers Verify & Add Next when in fast entry flow
    card.querySelector('#ed-name')?.addEventListener('keydown', evt => {
      if (evt.key === 'Enter') {
        evt.preventDefault();
        card.querySelector('#ed-code')?.focus();
      }
    });

    card.querySelector('#ed-cat')?.addEventListener('change', ev => {
      pushUndo();
      node.category = ev.target.value;
      if (node.category === 'entrance') node.is_portal = true;
      saveState();
      renderAll();
    });

    card.querySelector('#ed-level')?.addEventListener('change', ev => {
      pushUndo();
      const nextLvl = Math.max(1, Math.min(5, Number(ev.target.value) || 1));
      node.level = nextLvl;
      activeLevel = nextLvl;
      const fl = getActiveFloor();
      floorImgEl.src = fl.image_url;
      saveState();
      renderAll();
      showToast(`Moved "${node.name || node.node_id}" to Aras ${nextLvl}`);
    });

    card.querySelector('#ed-verified')?.addEventListener('change', ev => {
      pushUndo();
      node.verification_status = ev.target.value === 'verified' ? 'verified' : 'unverified';
      saveState();
      renderAll();
    });

    card.querySelector('#ed-wc')?.addEventListener('change', ev => {
      pushUndo();
      node.wheelchair_access = ev.target.value;
      saveState();
    });

    card.querySelectorAll('.n28a-tag-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        pushUndo();
        const tag = btn.dataset.tag;
        const set = new Set(node.tags || []);
        if (set.has(tag)) set.delete(tag);
        else set.add(tag);
        node.tags = [...set];
        btn.setAttribute('aria-pressed', String(set.has(tag)));
        saveState();
      });
    });

    card.querySelector('#ed-portal')?.addEventListener('change', ev => {
      pushUndo();
      node.is_portal = ev.target.checked;
      saveState();
    });

    const onCoordChange = () => {
      const floor = getActiveFloor();
      const nx = Math.max(0, Math.min(floor.width, Math.round(Number(card.querySelector('#ed-x')?.value) || 0)));
      const ny = Math.max(0, Math.min(floor.height, Math.round(Number(card.querySelector('#ed-y')?.value) || 0)));
      pushUndo();
      node.indoor_x = nx;
      node.indoor_y = ny;
      if (!node.is_portal) {
        const proj = projectN28AToWgs84(nx, ny, config);
        node.lat = proj.lat;
        node.lon = proj.lon;
      }
      saveState();
      renderAll();
    };
    card.querySelector('#ed-x')?.addEventListener('change', onCoordChange);
    card.querySelector('#ed-y')?.addEventListener('change', onCoordChange);

    card.querySelector('#ed-id')?.addEventListener('change', ev => {
      const nextId = ev.target.value.trim().replace(/\s+/g, '_').toUpperCase();
      if (!nextId || nextId === node.node_id) {
        ev.target.value = node.node_id;
        return;
      }
      if (state.nodes.some(n => n !== node && n.node_id === nextId)) {
        showToast(`ID "${nextId}" already exists`);
        ev.target.value = node.node_id;
        return;
      }
      pushUndo();
      node.node_id = nextId;
      selectedId = nextId;
      saveState();
      renderAll();
      showToast(`Renamed node ID to ${nextId}`);
    });

    card.querySelector('#btn-ed-back')?.addEventListener('click', () => {
      selectedId = null;
      renderAll();
    });

    card.querySelector('#btn-ed-verify-next')?.addEventListener('click', () => {
      pushUndo();
      node.name = node.name.trim() || node.node_id;
      node.verification_status = 'verified';
      node.observed_date = state.session.observed_date || node.observed_date;
      node.surveyor = state.session.surveyor || node.surveyor;
      addCategory = node.category;
      selectedId = null;
      saveState();
      renderCategoryChips();
      setMode('add');
      renderAll();
      showToast(`Verified "${node.name}" — tap next room on Aras ${activeLevel}`);
    });

    card.querySelector('#btn-ed-dup-near')?.addEventListener('click', duplicateSelectedNearby);

    card.querySelector('#btn-ed-clone-floors')?.addEventListener('click', () => {
      const checked = [...card.querySelectorAll('.ed-clone-lvl:checked')].map(el => Number(el.value));
      if (!checked.length) {
        showToast('Select at least one target floor');
        return;
      }
      pushUndo();
      const res = duplicateNodeToLevels(state, node, checked, config);
      saveState();
      renderAll();
      showToast(`Copied to ${res.created} floor(s)${res.skipped ? ` (${res.skipped} already present)` : ''}`);
    });

    card.querySelector('#btn-ed-preview')?.addEventListener('click', () => {
      setMode('preview');
      panToNode(node);
      showHoverCard(node, { pinned: true });
    });

    card.querySelector('#btn-ed-delete')?.addEventListener('click', () => deleteNode(node.node_id));
  }

  function renderEditor() {
    const host = document.getElementById('n28a-editor-host');
    if (!host) return;
    host.innerHTML = '';
    const selNode = selectedId ? getNodeById(selectedId) : null;
    if (selNode) {
      renderNodeEditor(host, selNode);
    } else {
      renderDirectory(host);
    }
  }

  function renderAll() {
    renderFloorRailAndStats();
    renderPins();
    renderEditor();
  }

  // ---- Viewport Pan, Wheel Zoom, Pinch Zoom & Tap-to-Place ----
  const activePointers = new Map();
  let panState = null;
  let pinchState = null;

  viewportEl.addEventListener('pointerdown', evt => {
    if (evt.button !== 0 && evt.pointerType === 'mouse') return;
    activePointers.set(evt.pointerId, { x: evt.clientX, y: evt.clientY });

    try {
      viewportEl.setPointerCapture(evt.pointerId);
    } catch {
      // Ignore capture errors
    }

    if (activePointers.size === 2) {
      const pts = [...activePointers.values()];
      pinchState = {
        startDist: Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y) || 1,
        startScale: scale,
        startTx: tx,
        startTy: ty,
        midX: (pts[0].x + pts[1].x) / 2,
        midY: (pts[0].y + pts[1].y) / 2,
      };
      panState = null;
      return;
    }

    if (activePointers.size === 1) {
      panState = {
        pointerId: evt.pointerId,
        startX: evt.clientX,
        startY: evt.clientY,
        startTx: tx,
        startTy: ty,
        moved: false,
      };
    }
  });

  viewportEl.addEventListener('pointermove', evt => {
    // Live pixel coordinate readout under cursor
    if (evt.pointerType === 'mouse') {
      const pt = clientToImageCoords(evt.clientX, evt.clientY);
      const floor = getActiveFloor();
      if (pt.x >= 0 && pt.y >= 0 && pt.x <= floor.width && pt.y <= floor.height) {
        updateCanvasBadge(Math.round(pt.x), Math.round(pt.y));
      }
    }

    if (!activePointers.has(evt.pointerId)) return;
    activePointers.set(evt.pointerId, { x: evt.clientX, y: evt.clientY });

    if (pinchState && activePointers.size === 2) {
      const pts = [...activePointers.values()];
      const curDist = Math.hypot(pts[1].x - pts[0].x, pts[1].y - pts[0].y) || 1;
      const curMidX = (pts[0].x + pts[1].x) / 2;
      const curMidY = (pts[0].y + pts[1].y) / 2;
      const rect = viewportEl.getBoundingClientRect();
      const nextScale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, pinchState.startScale * (curDist / pinchState.startDist)));
      const ratio = nextScale / pinchState.startScale;
      const anchorX = pinchState.midX - rect.left;
      const anchorY = pinchState.midY - rect.top;
      tx = anchorX - (anchorX - pinchState.startTx) * ratio + (curMidX - pinchState.midX);
      ty = anchorY - (anchorY - pinchState.startTy) * ratio + (curMidY - pinchState.midY);
      scale = nextScale;
      applyWorldTransform();
      return;
    }

    if (panState && panState.pointerId === evt.pointerId) {
      const dx = evt.clientX - panState.startX;
      const dy = evt.clientY - panState.startY;
      if (!panState.moved && Math.hypot(dx, dy) > 6) {
        panState.moved = true;
        viewportEl.classList.add('is-panning');
        hideHoverCard({ force: true });
      }
      if (panState.moved) {
        tx = panState.startTx + dx;
        ty = panState.startTy + dy;
        applyWorldTransform();
      }
    }
  });

  function finishViewportPointer(evt) {
    const wasTap = panState && panState.pointerId === evt.pointerId && !panState.moved && activePointers.size === 1;
    activePointers.delete(evt.pointerId);
    if (activePointers.size < 2) pinchState = null;
    if (panState && panState.pointerId === evt.pointerId) {
      panState = null;
      viewportEl.classList.remove('is-panning');
    }

    if (!wasTap) return;

    if (mode === 'add') {
      const pt = clientToImageCoords(evt.clientX, evt.clientY);
      const floor = getActiveFloor();
      if (pt.x >= 0 && pt.y >= 0 && pt.x <= floor.width && pt.y <= floor.height) {
        placeNewNodeAt(Math.round(pt.x), Math.round(pt.y));
      } else {
        showToast('Tap inside the white floorplan image to place a node');
      }
    } else if (mode === 'preview') {
      hideHoverCard({ force: true });
    } else if (mode === 'select' && selectedId) {
      selectedId = null;
      renderAll();
    }
  }

  viewportEl.addEventListener('pointerup', finishViewportPointer);
  viewportEl.addEventListener('pointercancel', finishViewportPointer);

  viewportEl.addEventListener(
    'wheel',
    evt => {
      evt.preventDefault();
      const factor = evt.deltaY < 0 ? 1.15 : 1 / 1.15;
      zoomAt(factor, evt.clientX, evt.clientY);
    },
    { passive: false }
  );

  // ---- Toolbar, Canvas Buttons, Import/Export & Keyboard Shortcuts ----
  function downloadTextFile(filename, text, mime) {
    const blob = new Blob([text], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.append(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  document.querySelectorAll('.n28a-mode-btn').forEach(btn => {
    btn.addEventListener('click', () => setMode(btn.dataset.mode));
  });

  document.getElementById('btn-exit-preview')?.addEventListener('click', () => setMode('select'));
  document.getElementById('btn-n28a-undo')?.addEventListener('click', doUndo);
  document.getElementById('btn-n28a-redo')?.addEventListener('click', doRedo);

  document.getElementById('btn-n28a-zoom-in')?.addEventListener('click', () => zoomAt(1.25));
  document.getElementById('btn-n28a-zoom-out')?.addEventListener('click', () => zoomAt(1 / 1.25));
  document.getElementById('btn-n28a-fit')?.addEventListener('click', fitFloorplan);

  document.getElementById('btn-n28a-labels')?.addEventListener('click', ev => {
    const order = ['all', 'hover', 'off'];
    labelMode = order[(order.indexOf(labelMode) + 1) % order.length];
    const btn = ev.currentTarget;
    btn.setAttribute('aria-pressed', String(labelMode !== 'off'));
    btn.textContent = labelMode === 'all' ? 'LBL' : labelMode === 'hover' ? 'HVR' : 'OFF';
    renderPins();
    showToast(
      labelMode === 'all'
        ? 'Labels: showing all room names'
        : labelMode === 'hover'
          ? 'Labels: hover card only'
          : 'Labels: hidden'
    );
  });

  document.getElementById('btn-n28a-ghosts')?.addEventListener('click', ev => {
    showGhosts = !showGhosts;
    ev.currentTarget.setAttribute('aria-pressed', String(showGhosts));
    renderGhosts();
  });

  // Mobile sheet toggle
  const asideEl = document.getElementById('n28a-aside');
  const sheetToggleEl = document.getElementById('n28a-sheet-toggle');
  sheetToggleEl?.addEventListener('click', () => {
    const collapsed = asideEl.classList.toggle('is-collapsed');
    sheetToggleEl.setAttribute('aria-expanded', String(!collapsed));
    requestAnimationFrame(fitFloorplan);
  });

  // Session defaults
  const surveyorEl = document.getElementById('n28a-surveyor');
  const dateEl = document.getElementById('n28a-date');
  const defaultStatusEl = document.getElementById('n28a-default-status');
  if (surveyorEl) {
    surveyorEl.value = state.session.surveyor || 'S1';
    surveyorEl.addEventListener('change', () => {
      state.session.surveyor = surveyorEl.value;
      saveState();
    });
  }
  if (dateEl) {
    dateEl.value = state.session.observed_date || new Date().toISOString().slice(0, 10);
    dateEl.addEventListener('change', () => {
      state.session.observed_date = dateEl.value;
      saveState();
    });
  }
  if (defaultStatusEl) {
    defaultStatusEl.value = state.session.default_status || 'verified';
    defaultStatusEl.addEventListener('change', () => {
      state.session.default_status = defaultStatusEl.value;
      saveState();
    });
  }

  // Export & Import JSON
  document.getElementById('btn-n28a-export-json')?.addEventListener('click', () => {
    const payload = buildN28AJsonPayload(state, config);
    const stamp = state.session.observed_date || new Date().toISOString().slice(0, 10);
    downloadTextFile(
      `n28a_indoor_nodes_${stamp}.json`,
      JSON.stringify(payload, null, 2) + '\n',
      'application/json;charset=utf-8'
    );
    showToast(`Saved ${state.nodes.length} N28A node(s) to JSON`);
  });

  const fileJsonEl = document.getElementById('file-n28a-import-json');
  document.getElementById('btn-n28a-import-json')?.addEventListener('click', () => fileJsonEl?.click());
  fileJsonEl?.addEventListener('change', async ev => {
    const file = ev.target.files?.[0];
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text());
      pushUndo();
      const res = mergeSurveyStates(state, parsed, config);
      state.nodes = res.mergedNodes;
      saveState();
      renderAll();
      showToast(`Merged JSON: +${res.added} added, ${res.updated} updated`);
    } catch {
      showToast('Could not read JSON file — check file format');
    }
    fileJsonEl.value = '';
  });

  // Export & Import nodes.csv
  document.getElementById('btn-n28a-export-csv')?.addEventListener('click', () => {
    const csv = buildNodesCsv(state);
    downloadTextFile('nodes.csv', csv, 'text/csv;charset=utf-8');
    showToast(`Exported ${state.nodes.length} N28A node(s) to nodes.csv`);
  });

  const fileCsvEl = document.getElementById('file-n28a-import-csv');
  document.getElementById('btn-n28a-import-csv')?.addEventListener('click', () => fileCsvEl?.click());
  fileCsvEl?.addEventListener('change', async ev => {
    const file = ev.target.files?.[0];
    if (!file) return;
    try {
      const nodes = parseNodesCsv(await file.text(), config);
      if (!nodes.length) {
        showToast('No N28A rows found in CSV');
      } else {
        pushUndo();
        const res = mergeSurveyStates(state, { nodes }, config);
        state.nodes = res.mergedNodes;
        saveState();
        renderAll();
        showToast(`Imported CSV: +${res.added} added, ${res.updated} updated`);
      }
    } catch {
      showToast('Could not parse CSV file');
    }
    fileCsvEl.value = '';
  });

  // Copy WhatsApp summary
  document.getElementById('btn-n28a-copy-summary')?.addEventListener('click', async () => {
    const text = buildWhatsAppSummary(state);
    try {
      await navigator.clipboard.writeText(text);
      showToast('Copied floor-by-floor progress summary');
    } catch {
      window.prompt('Copy N28A progress summary:', text);
    }
  });

  // Reset to starter anchors
  document.getElementById('btn-n28a-reset')?.addEventListener('click', () => {
    if (!window.confirm('Reset all N28A nodes to the 2 starter entrance anchors? (You can still Undo with Ctrl+Z.)')) {
      return;
    }
    pushUndo();
    state = createStarterState(state.session.observed_date);
    selectedId = null;
    saveState();
    renderAll();
    showToast('Reset to starter N28A entrance anchors');
  });

  // Global keyboard shortcuts
  window.addEventListener('keydown', evt => {
    const tag = (evt.target?.tagName || '').toLowerCase();
    const isTyping = tag === 'input' || tag === 'textarea' || tag === 'select' || evt.target?.isContentEditable;

    if ((evt.ctrlKey || evt.metaKey) && evt.key.toLowerCase() === 'z') {
      if (!isTyping) {
        evt.preventDefault();
        if (evt.shiftKey) doRedo();
        else doUndo();
      }
      return;
    }
    if ((evt.ctrlKey || evt.metaKey) && evt.key.toLowerCase() === 'y') {
      if (!isTyping) {
        evt.preventDefault();
        doRedo();
      }
      return;
    }
    if (isTyping) return;

    if (evt.key === '1') setMode('select');
    else if (evt.key === '2') setMode('add');
    else if (evt.key === '3') setMode('preview');
    else if (evt.key === '+' || evt.key === '=') zoomAt(1.2);
    else if (evt.key === '-') zoomAt(1 / 1.2);
    else if (evt.key === '0') fitFloorplan();
    else if (evt.key === 'Escape') {
      if (mode === 'preview') setMode('select');
      else if (selectedId) {
        selectedId = null;
        renderAll();
      }
    } else if ((evt.key === 'Delete' || evt.key === 'Backspace') && selectedId) {
      evt.preventDefault();
      deleteNode(selectedId);
    }
  });

  // Keep viewport centered on window resize
  new ResizeObserver(() => {
    applyWorldTransform();
  }).observe(viewportEl);

  // Initial render
  renderCategoryChips();
  renderLegend();
  const initFloor = getActiveFloor();
  floorImgEl.src = initFloor.image_url;
  setMode('select');
  renderAll();
  updateHistoryButtons();
  requestAnimationFrame(fitFloorplan);

  // If no local draft exists yet and running on Flask (not portable offline mode),
  // hydrate from the saved N28A surveyed directory so future edits start from all 154 rooms.
  if (!hadSavedLocalDraft && !window.__UTM_N28A_PORTABLE__ && typeof fetch === 'function') {
    fetch('/api/indoor/poi/N28A')
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        if (!data || !Array.isArray(data.nodes) || !data.nodes.length) return;
        const today = new Date().toISOString().slice(0, 10);
        state.nodes = data.nodes.map(n => normalizeNode(n, config, today));
        saveState();
        renderAll();
        showToast(`Loaded ${state.nodes.length} saved N28A room nodes`);
      })
      .catch(() => {
        // Offline or API unavailable: keep starter anchors silently
      });
  }
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initBrowserApp);
  } else {
    initBrowserApp();
  }
}
