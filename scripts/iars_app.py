"""Bridge between a CSV dataset and the application: imports the CSVs into an in-memory SQLite database
with scripts/init_database.py, so the benchmark sees exactly what the deployed app would load.

Needs the packages in requirements.txt.
"""
from __future__ import annotations

import sys
from pathlib import Path

from iars_data import REPO_ROOT

for folder in (REPO_ROOT, REPO_ROOT / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))


class AppGraph:
    def __init__(self, data_dir: Path):
        from app.database.connection import apply_schema, connect_db
        from init_database import import_csv_dir

        self.conn = connect_db(":memory:")
        apply_schema(self.conn)
        self.counts = import_csv_dir(self.conn, data_dir)

    def read(self) -> tuple[list[dict], list[dict], list[dict]]:
        from app.database import repository

        return (repository.list_nodes(self.conn),
                repository.list_edges(self.conn, include_blocked=True),
                repository.list_buildings(self.conn))


def survey_edge_id(edge_id: str) -> str:
    return edge_id[:-4] if edge_id.endswith("_REV") else edge_id


def same_place() -> dict:
    return {"found": True, "route": [], "warnings": [],
            "explanation": "Start and destination are the same location."}
