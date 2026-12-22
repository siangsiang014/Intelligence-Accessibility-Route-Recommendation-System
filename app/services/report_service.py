"""Business logic for user barrier reports and administrator verification."""

from __future__ import annotations

import sqlite3
from typing import Any

from app.cognitive import route_engine as cognitive_route_engine
from app.database import repository
from app.services.validation import ValidationError


class ReportNotFoundError(LookupError):
    """Raised when a report ID does not exist."""


class ReportStateConflictError(ValueError):
    """Raised when an admin review action is invalid for the report's current status."""


_ALLOWED_SOURCE_STATUSES: dict[str, tuple[str, ...]] = {
    "approve": ("pending",),
    "reject": ("pending",),
    "resolve": ("approved",),
}


def _notify_cognitive_graph_updated() -> None:
    """Refresh/invalidate cached cognitive graph and fuzzy tables after DB edits.

    Per Design Sections 2.3 and 3.4, precomputed difficulty tables and the
    in-memory routing graph are refreshed whenever an approved change updates
    the persistent SQLite store.
    """
    for hook_name in ("refresh_cache", "invalidate_cache", "rebuild_graph"):
        hook = getattr(cognitive_route_engine, hook_name, None)
        if callable(hook):
            hook()
            return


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
    """Apply an admin review action and synchronize walkway/lift status.

    - Approving a `broken_lift` report marks the linked edge (and reverse pair)
      out of service (`in_service = 0`, enforced by R6).
    - Approving other edge barrier reports marks the linked edge (and reverse
      pair) blocked (`is_blocked = 1`, enforced by R5).
    - Resolving restores `in_service = 1` or `is_blocked = 0` once no other
      approved reports of that category remain on the edge pair.
    - Rejecting leaves the routing graph untouched.
    """
    existing = repository.get_report(conn, report_id)
    if existing is None:
        raise ReportNotFoundError(f"Report {report_id} not found.")

    current_status = str(existing.get("status", "")).strip().lower()
    allowed_from = _ALLOWED_SOURCE_STATUSES.get(action, ())
    if current_status not in allowed_from:
        expected = " or ".join(allowed_from) if allowed_from else "a valid state"
        raise ReportStateConflictError(
            f"Cannot '{action}' report #{report_id} while its status is '{current_status}' "
            f"(must be '{expected}')."
        )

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
    edge_in_service: bool | None = None
    edge_id = existing.get("edge_id")
    is_lift_report = existing.get("issue_type") == "broken_lift"

    if edge_id:
        if new_status == "approved":
            if is_lift_report:
                edge_updated = repository.set_edge_in_service(conn, edge_id, False)
            else:
                edge_updated = repository.set_edge_blocked(conn, edge_id, True)
        elif new_status == "resolved":
            if is_lift_report:
                remaining_lift = repository.count_approved_reports_for_edge(
                    conn, edge_id, issue_type="broken_lift"
                )
                if remaining_lift == 0:
                    edge_updated = repository.set_edge_in_service(conn, edge_id, True)
            else:
                remaining_block = repository.count_approved_reports_for_edge(
                    conn, edge_id, exclude_issue_type="broken_lift"
                )
                if remaining_block == 0:
                    edge_updated = repository.set_edge_blocked(conn, edge_id, False)

        edge = repository.get_edge(conn, edge_id)
        if edge is not None:
            edge_is_blocked = bool(edge["is_blocked"])
            edge_in_service = bool(edge["in_service"])

    conn.commit()

    if edge_updated:
        _notify_cognitive_graph_updated()

    return {
        "report": updated_report,
        "edge_updated": edge_updated,
        "edge_is_blocked": edge_is_blocked,
        "edge_in_service": edge_in_service,
    }
