"""Business logic for user barrier reports and administrator verification."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.cognitive import fuzzy_engine, route_engine as cognitive_route_engine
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

_SNAPSHOT_FIELDS: tuple[str, ...] = (
    "is_blocked",
    "in_service",
    "stairs",
    "stair_count",
    "kerb",
    "width_m",
    "slope_deg",
    "surface",
    "surface_score",
)


def _notify_cognitive_graph_updated() -> None:
    """Refresh/invalidate cached cognitive graph and fuzzy tables after DB edits."""
    repository.invalidate_graph_cache()
    fuzzy_engine.reset_cache()
    for hook_name in ("refresh_cache", "invalidate_cache", "rebuild_graph"):
        hook = getattr(cognitive_route_engine, hook_name, None)
        if callable(hook):
            hook()
            break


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


def _capture_baseline_snapshot(
    conn: sqlite3.Connection, paired_ids: list[str]
) -> dict[str, dict[str, Any]]:
    """Capture or inherit the untouched survey baseline attributes for `paired_ids`."""
    active_approved = repository.list_approved_reports_for_edges(conn, paired_ids)
    for rep in active_approved:
        raw_snap = rep.get("edge_snapshot_json")
        if raw_snap:
            try:
                parsed = json.loads(raw_snap)
                if isinstance(parsed, dict) and parsed:
                    return parsed
            except (TypeError, ValueError):
                pass

    snapshot: dict[str, dict[str, Any]] = {}
    for eid in paired_ids:
        edge = repository.get_edge(conn, eid)
        if edge is not None:
            snapshot[eid] = {col: edge.get(col) for col in _SNAPSHOT_FIELDS}
    return snapshot


def _fallback_baseline_for_legacy_report(
    conn: sqlite3.Connection, paired_ids: list[str], issue_type: str
) -> dict[str, dict[str, Any]]:
    """Construct a safe fallback baseline if an approved report predates `edge_snapshot_json`."""
    snapshot: dict[str, dict[str, Any]] = {}
    for eid in paired_ids:
        edge = repository.get_edge(conn, eid)
        if edge is None:
            continue
        attrs = {col: edge.get(col) for col in _SNAPSHOT_FIELDS}
        if issue_type == "broken_lift":
            attrs["in_service"] = 1
        elif issue_type in ("blocked", "flooding", "other"):
            attrs["is_blocked"] = 0
        snapshot[eid] = attrs
    return snapshot


def _apply_issue_overlay(attrs: dict[str, Any], issue_type: str) -> None:
    """Overlay a single approved report's effect onto an edge attribute dict."""
    if issue_type == "broken_lift":
        attrs["in_service"] = 0
    elif issue_type in ("blocked", "flooding", "other"):
        attrs["is_blocked"] = 1
    elif issue_type == "stairs_unmarked":
        attrs["stairs"] = "yes"
    elif issue_type == "uncut_kerb":
        attrs["kerb"] = "uncut"
    elif issue_type == "narrow_path":
        cur_w = attrs.get("width_m")
        attrs["width_m"] = min(float(cur_w), 0.75) if cur_w is not None else 0.75
    elif issue_type == "steep_slope":
        cur_s = attrs.get("slope_deg")
        attrs["slope_deg"] = max(float(cur_s), 9.0) if cur_s is not None else 9.0
    elif issue_type == "surface_damage":
        cur_sc = attrs.get("surface_score")
        attrs["surface"] = "rough_paved"
        attrs["surface_score"] = max(float(cur_sc), 6.0) if cur_sc is not None else 6.0
    else:
        attrs["is_blocked"] = 1


def _recompute_edge_pair_state(
    conn: sqlite3.Connection,
    paired_ids: list[str],
    baseline_by_edge: dict[str, dict[str, Any]],
) -> bool:
    """Recompute edge attributes from baseline survey snapshot + all active approved reports."""
    active_approved = repository.list_approved_reports_for_edges(conn, paired_ids)
    updated = False
    for eid in paired_ids:
        base = baseline_by_edge.get(eid)
        if base is None:
            edge = repository.get_edge(conn, eid)
            if edge is None:
                continue
            base = {col: edge.get(col) for col in _SNAPSHOT_FIELDS}
        target = dict(base)
        for rep in active_approved:
            _apply_issue_overlay(target, str(rep.get("issue_type") or "blocked").lower())
        updated = (
            repository.update_edge_attributes(
                conn, eid, target, include_reverse=False
            )
            or updated
        )
    return updated


def review_report(
    conn: sqlite3.Connection,
    *,
    report_id: int,
    action: str,
    admin_id: int,
    admin_note: str = "",
) -> dict[str, Any]:
    """Apply an admin review action and synchronize walkway/lift accessibility attributes.

    - `broken_lift`: marks the linked edge pair out of service (`in_service = 0`, R6).
    - `blocked`, `flooding`, `other`: marks the linked edge pair closed (`is_blocked = 1`, R5).
    - Profile-specific structural barriers update only their target attribute so unaffected
      profiles remain passable (`stairs_unmarked` -> `stairs='yes'` R1/R3; `uncut_kerb` ->
      `kerb='uncut'` R2/R4; `narrow_path` -> `width_m <= 0.75` R7; `steep_slope` ->
      `slope_deg >= 9.0` R8; `surface_damage` -> `surface='rough_paved'`, `surface_score >= 6.0`).
    - `resolve`: restores the pre-report survey baseline snapshot (re-applying any other still-active
      approved reports on the edge pair) without wiping pre-existing survey closures.
    - `reject`: leaves the routing graph untouched.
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

    edge_id = existing.get("edge_id")
    issue_type = str(existing.get("issue_type") or "blocked").strip().lower()
    paired_ids = repository.get_paired_edge_ids(conn, edge_id) if edge_id else []
    baseline_by_edge: dict[str, dict[str, Any]] = {}

    if paired_ids and new_status == "approved":
        baseline_by_edge = _capture_baseline_snapshot(conn, paired_ids)
        repository.set_report_edge_snapshot(
            conn, report_id, json.dumps(baseline_by_edge)
        )
    elif paired_ids and new_status == "resolved":
        raw_snap = existing.get("edge_snapshot_json")
        if raw_snap:
            try:
                parsed = json.loads(raw_snap)
                if isinstance(parsed, dict):
                    baseline_by_edge = parsed
            except (TypeError, ValueError):
                baseline_by_edge = {}
        if not baseline_by_edge:
            baseline_by_edge = _fallback_baseline_for_legacy_report(
                conn, paired_ids, issue_type
            )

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

    if edge_id:
        if new_status in ("approved", "resolved") and paired_ids:
            edge_updated = _recompute_edge_pair_state(conn, paired_ids, baseline_by_edge)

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
