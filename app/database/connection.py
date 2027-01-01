"""SQLite connection management and schema initialization."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import current_app, g
from werkzeug.security import generate_password_hash

SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"


def connect_db(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection with Row factory and foreign keys enabled."""
    path_str = str(db_path)
    if path_str != ":memory:":
        Path(path_str).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path_str)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def get_db() -> sqlite3.Connection:
    """Return a request-scoped SQLite connection stored on Flask `g`."""
    if "db" not in g:
        db_path = current_app.config["DATABASE_PATH"]
        g.db = connect_db(db_path)
    return g.db


def close_db(_exc: BaseException | None = None) -> None:
    """Close the request-scoped SQLite connection if opened."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


_COLUMN_MIGRATIONS: dict[str, list[tuple[str, str]]] = {
    "buildings": [
        ("step_free_entrance_ids", "TEXT DEFAULT ''"),
        ("accessible_toilet", "TEXT NOT NULL DEFAULT 'unknown'"),
        ("facilities", "TEXT DEFAULT ''"),
    ],
    "nodes": [
        ("indoor_x", "REAL"),
        ("indoor_y", "REAL"),
    ],
    "edges": [
        ("edge_type", "TEXT NOT NULL DEFAULT 'walkway'"),
        ("surface_score", "REAL"),
        ("kerb", "TEXT NOT NULL DEFAULT 'unknown'"),
        ("slippery_when_wet", "TEXT NOT NULL DEFAULT 'unknown'"),
        ("waypoints_json", "TEXT"),
    ],
    "reports": [
        ("edge_snapshot_json", "TEXT"),
    ],
}


def _ensure_schema_columns(conn: sqlite3.Connection) -> None:
    """Add new columns to pre-existing SQLite databases without losing data."""
    for table, columns in _COLUMN_MIGRATIONS.items():
        existing = {
            row["name"]
            for row in conn.execute(f"PRAGMA table_info({table})").fetchall()
        }
        if not existing:
            continue
        for col_name, col_def in columns:
            if col_name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")


def apply_schema(conn: sqlite3.Connection) -> None:
    """Run additive migrations on pre-existing tables, then apply schema.sql."""
    _ensure_schema_columns(conn)
    schema_sql = SCHEMA_PATH.read_text(encoding="utf-8")
    conn.executescript(schema_sql)
    _ensure_schema_columns(conn)
    conn.commit()


def ensure_default_admin(
    conn: sqlite3.Connection,
    username: str,
    password: str,
) -> None:
    """Create a default administrator account if no admin exists yet."""
    row = conn.execute("SELECT COUNT(*) AS cnt FROM admins").fetchone()
    if row["cnt"] == 0 and username and password:
        password_hash = generate_password_hash(password)
        conn.execute(
            "INSERT INTO admins (username, password_hash) VALUES (?, ?)",
            (username, password_hash),
        )
        conn.commit()


def _maybe_seed_default_sample_graph(conn: sqlite3.Connection) -> None:
    """Populate an empty development database with `sample_graph.json` so fresh clones work."""
    row = conn.execute("SELECT COUNT(*) AS cnt FROM nodes").fetchone()
    if row is not None and int(row["cnt"]) > 0:
        return
    sample_path = SCHEMA_PATH.parent.parent.parent / "data" / "sample" / "sample_graph.json"
    if not sample_path.exists():
        return
    try:
        from scripts.init_database import import_sample_json

        import_sample_json(conn, sample_path)
    except Exception:
        # Never block app startup if optional sample seeding cannot run.
        return


def init_db(
    db_path: str | Path | None = None,
    *,
    admin_username: str | None = None,
    admin_password: str | None = None,
    auto_seed_sample: bool | None = None,
) -> None:
    """Initialize database schema and ensure a default admin exists."""
    target_path = db_path or current_app.config["DATABASE_PATH"]
    username = (
        admin_username
        if admin_username is not None
        else current_app.config.get("ADMIN_USERNAME", "admin")
    )
    password = (
        admin_password
        if admin_password is not None
        else current_app.config.get("ADMIN_PASSWORD", "admin123")
    )
    should_seed = (
        auto_seed_sample
        if auto_seed_sample is not None
        else (
            bool(current_app.config.get("AUTO_SEED_SAMPLE_GRAPH", False))
            and not bool(current_app.config.get("TESTING", False))
        )
    )

    if str(target_path) == ":memory:":
        conn = get_db()
        apply_schema(conn)
        ensure_default_admin(conn, username, password)
        return

    conn = connect_db(target_path)
    try:
        apply_schema(conn)
        ensure_default_admin(conn, username, password)
        if should_seed:
            _maybe_seed_default_sample_graph(conn)
    finally:
        conn.close()
