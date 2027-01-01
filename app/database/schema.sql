-- SQLite schema for the Intelligent Accessibility Route Recommendation System (IARS).
-- Aligns with Design Sections 2.0 & 3.0 (building frames, multigraph edge attributes,
-- R1-R7 hard rules, Mamdani fuzzy inputs, provenance tracking, and admin-verified reports).
-- Privacy note: No personal user location history is stored in this database.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS buildings (
    building_id            TEXT PRIMARY KEY,
    name                   TEXT NOT NULL,
    description            TEXT DEFAULT '',
    entrance_node_ids      TEXT DEFAULT '',
    step_free_entrance_ids TEXT DEFAULT '',
    lift_available         TEXT NOT NULL DEFAULT 'unknown'
                           CHECK (lift_available IN ('yes', 'no', 'unknown')),
    lift_open              TEXT,
    lift_close             TEXT,
    lift_days              TEXT DEFAULT 'daily',
    ramp_locations         TEXT DEFAULT '',
    accessible_toilet      TEXT NOT NULL DEFAULT 'unknown'
                           CHECK (accessible_toilet IN ('yes', 'no', 'unknown')),
    facilities             TEXT DEFAULT '',
    source                 TEXT NOT NULL DEFAULT 'field_survey'
                           CHECK (source IN ('osm', 'field_survey', 'user_report', 'synthetic')),
    observed_date          TEXT,
    verification_status    TEXT NOT NULL DEFAULT 'unverified'
                           CHECK (verification_status IN ('verified', 'unverified', 'disputed')),
    notes                  TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS nodes (
    node_id             TEXT PRIMARY KEY,
    name                TEXT NOT NULL,
    node_type           TEXT NOT NULL
                        CHECK (node_type IN ('building', 'entrance', 'junction', 'level')),
    building_id         TEXT REFERENCES buildings(building_id) ON DELETE SET NULL,
    level               INTEGER NOT NULL DEFAULT 0,
    lat                 REAL NOT NULL CHECK (lat >= -90.0 AND lat <= 90.0),
    lon                 REAL NOT NULL CHECK (lon >= -180.0 AND lon <= 180.0),
    indoor_x            REAL CHECK (indoor_x IS NULL OR indoor_x >= 0.0),
    indoor_y            REAL CHECK (indoor_y IS NULL OR indoor_y >= 0.0),
    source              TEXT NOT NULL DEFAULT 'field_survey'
                        CHECK (source IN ('osm', 'field_survey', 'user_report', 'synthetic')),
    osm_ref             TEXT,
    observed_date       TEXT,
    verification_status TEXT NOT NULL DEFAULT 'unverified'
                        CHECK (verification_status IN ('verified', 'unverified', 'disputed')),
    notes               TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS edges (
    edge_id              TEXT PRIMARY KEY,
    from_node            TEXT NOT NULL REFERENCES nodes(node_id) ON DELETE CASCADE,
    to_node              TEXT NOT NULL REFERENCES nodes(node_id) ON DELETE CASCADE,
    edge_type            TEXT NOT NULL DEFAULT 'walkway'
                         CHECK (edge_type IN (
                             'walkway', 'ramp', 'stairs', 'bridge', 'lift', 'corridor', 'road'
                         )),
    distance_m           REAL NOT NULL CHECK (distance_m > 0),
    stairs               TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (stairs IN ('yes', 'no', 'unknown')),
    stair_count          INTEGER CHECK (stair_count IS NULL OR stair_count >= 0),
    ramp                 TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (ramp IN ('yes', 'no', 'unknown')),
    slope_deg            REAL CHECK (slope_deg IS NULL OR (slope_deg >= 0 AND slope_deg <= 45)),
    width_m              REAL CHECK (width_m IS NULL OR (width_m >= 0.3 AND width_m <= 50.0)),
    surface              TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (surface IN (
                             'smooth_paved', 'rough_paved', 'tiles', 'gravel', 'grass', 'dirt', 'unknown'
                         )),
    surface_score        REAL CHECK (surface_score IS NULL OR (surface_score >= 0 AND surface_score <= 10)),
    kerb                 TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (kerb IN ('none', 'cut', 'uncut', 'unknown')),
    covered              TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (covered IN ('yes', 'partial', 'no', 'unknown')),
    slippery_when_wet    TEXT NOT NULL DEFAULT 'unknown'
                         CHECK (slippery_when_wet IN ('yes', 'no', 'unknown')),
    obstacles            TEXT,
    shared_with_vehicles INTEGER NOT NULL DEFAULT 0 CHECK (shared_with_vehicles IN (0, 1)),
    open_hours           TEXT,
    in_service           INTEGER NOT NULL DEFAULT 1 CHECK (in_service IN (0, 1)),
    is_blocked           INTEGER NOT NULL DEFAULT 0 CHECK (is_blocked IN (0, 1)),
    source               TEXT NOT NULL DEFAULT 'field_survey'
                         CHECK (source IN ('osm', 'field_survey', 'user_report', 'synthetic')),
    osm_ref              TEXT,
    observed_date        TEXT,
    verification_status  TEXT NOT NULL DEFAULT 'unverified'
                         CHECK (verification_status IN ('verified', 'unverified', 'disputed')),
    surveyor             TEXT,
    waypoints_json       TEXT,
    notes                TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS admins (
    admin_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS reports (
    report_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    edge_id        TEXT REFERENCES edges(edge_id) ON DELETE SET NULL,
    node_id        TEXT REFERENCES nodes(node_id) ON DELETE SET NULL,
    location_label TEXT NOT NULL,
    issue_type     TEXT NOT NULL
                   CHECK (issue_type IN (
                       'blocked', 'stairs_unmarked', 'broken_lift',
                       'uncut_kerb', 'narrow_path',
                       'steep_slope', 'surface_damage', 'flooding', 'other'
                   )),
    description    TEXT NOT NULL,
    is_temporary   INTEGER NOT NULL DEFAULT 1 CHECK (is_temporary IN (0, 1)),
    status         TEXT NOT NULL DEFAULT 'pending'
                   CHECK (status IN ('pending', 'approved', 'rejected', 'resolved')),
    admin_note     TEXT DEFAULT '',
    edge_snapshot_json TEXT,
    reviewed_by    INTEGER REFERENCES admins(admin_id) ON DELETE SET NULL,
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    reviewed_at    TEXT,
    resolved_at    TEXT
);

CREATE INDEX IF NOT EXISTS idx_nodes_building   ON nodes(building_id);
CREATE INDEX IF NOT EXISTS idx_edges_from_to    ON edges(from_node, to_node);
CREATE INDEX IF NOT EXISTS idx_edges_type       ON edges(edge_type);
CREATE INDEX IF NOT EXISTS idx_edges_blocked    ON edges(is_blocked, in_service);
CREATE INDEX IF NOT EXISTS idx_reports_status   ON reports(status);
CREATE INDEX IF NOT EXISTS idx_reports_edge     ON reports(edge_id);
