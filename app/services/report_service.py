"""Business logic for user barrier reports and administrator verification."""

from __future__ import annotations

import sqlite3
from typing import Any

from app.database import repository
from app.services.validation import ValidationError


class ReportNotFoundError(LookupError):
    """Raised when a report ID does not exist."""


def submit_report(conn: sqlite3.Connection, data: dict[str, Any]) -> dict[str, Any]:
    """Validate referenced IDs and persist a new pending report without changing the map."""
    if data.get("edge_id") and repository.get_edge(conn, data["edge_id"]) is None:
        raise ValidationError(
            "Referenced walkway edge does not exist.",
            {"edge_id": f"Unknown edge_id '{data['edge_id']}'."},
        )
    if data.get("node_id") and repository.get_node(conn, data["node_id"]) is None:
        raise ValidationError(
            "Referenced location node does not exist.",
            {"node_id": f"Unknown node_id '{data['node_id']}'."},
        )

    return repository.create_report(conn, data)


def review_report(
    conn: sqlite3.Connection,
    *,
    report_id: int,
    action: str,
    admin_id: int,
    admin_note: str = "",
) -> dict[str, Any]:
    """Apply an admin review action and synchronize walkway blocked status."""
    existing = repository.get_report(conn, report_id)
    if existing is None:
        raise ReportNotFoundError(f"Report {report_id} not found.")

    action_to_status = {
        "approve": "approved",
        "reject": "rejected",
        "resolve": "resolved",
    }
    new_status = action_to_status[action]

    updated_report = repository.update_report_status(
        conn,
        report_id=report_id,
        status=new_status,
        admin_id=admin_id,
        admin_note=admin_note,
    )

    edge_updated = False
    edge_is_blocked: bool | None = None
    edge_id = existing.get("edge_id")

    if edge_id:
        if new_status == "approved":
            edge_updated = repository.set_edge_blocked(conn, edge_id, True)
            edge_is_blocked = True
        elif new_status == "resolved":
            remaining_approved = repository.count_approved_reports_for_edge(
                conn, edge_id
            )
            if remaining_approved == 0:
                edge_updated = repository.set_edge_blocked(conn, edge_id, False)
                edge_is_blocked = False
            else:
                edge_is_blocked = True
        else:
            edge = repository.get_edge(conn, edge_id)
            edge_is_blocked = bool(edge["is_blocked"]) if edge else None

    conn.commit()

    return {
        "report": updated_report,
        "edge_updated": edge_updated,
        "edge_is_blocked": edge_is_blocked,
    }
