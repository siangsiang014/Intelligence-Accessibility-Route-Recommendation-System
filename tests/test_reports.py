"""Integration tests for barrier reporting and administrator verification lifecycle."""

from __future__ import annotations

from datetime import date, timedelta

from app.database import repository
from app.database.connection import connect_db


def _login_admin(client):
    res = client.post(
        "/api/admin/login",
        json={"username": "admin", "password": "secret-password"},
    )
    assert res.status_code == 200
    assert res.get_json()["authenticated"] is True


def test_admin_endpoints_require_authentication(client):
    res = client.get("/api/admin/reports")
    assert res.status_code == 401
    assert res.get_json()["error"] == "unauthorized"

    bad_login = client.post(
        "/api/admin/login",
        json={"username": "admin", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401


def test_report_submission_and_admin_approve_resolve_lifecycle(client):
    # 1. Public user submits a report on E_RAMP_1
    submit = client.post(
        "/api/reports",
        json={
            "edge_id": "E_RAMP_1",
            "location_label": "Covered ramp from N28A",
            "issue_type": "blocked",
            "description": "Construction barriers blocking the ramp.",
            "is_temporary": True,
        },
    )
    assert submit.status_code == 201
    report_id = submit.get_json()["report_id"]
    assert submit.get_json()["status"] == "pending"

    # 2. Before admin approval, wheelchair route MUST still be reachable (with pending warning)
    before_approval = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "10:00",
        },
    ).get_json()
    assert before_approval["reachable"] is True
    assert any("E_RAMP_1" in w and "pending" in w.lower() for w in before_approval["warnings"])

    # 3. Admin logs in and lists pending reports
    _login_admin(client)
    listed = client.get("/api/admin/reports?status=pending")
    assert listed.status_code == 200
    assert listed.get_json()["count"] == 1

    # 4. Admin approves report -> edge E_RAMP_1 becomes blocked
    approve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "approve", "admin_note": "Verified on site."},
    )
    assert approve.status_code == 200
    approve_body = approve.get_json()
    assert approve_body["report"]["status"] == "approved"
    assert approve_body["edge_is_blocked"] is True
    assert approve_body["edge_in_service"] is True

    # 5. Wheelchair route is now blocked and returns graceful unreachable fallback
    while_blocked = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "10:00",
        },
    ).get_json()
    assert while_blocked["reachable"] is False
    assert while_blocked["nearest_reachable_node"]["node_id"] == "N28A_ENT"

    # 6. Admin resolves report -> edge E_RAMP_1 re-opens
    resolve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "resolve", "admin_note": "Barriers removed."},
    )
    assert resolve.status_code == 200
    assert resolve.get_json()["report"]["status"] == "resolved"
    assert resolve.get_json()["edge_is_blocked"] is False

    # 7. Wheelchair route is reachable again
    after_resolve = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "10:00",
        },
    )
    assert after_resolve.get_json()["reachable"] is True

    # 8. Admin logout clears session
    logout = client.post("/api/admin/logout")
    assert logout.status_code == 200
    assert client.get("/api/admin/reports").status_code == 401


def test_broken_lift_report_toggles_in_service_on_bidirectional_pair(app, client):
    """Approving/resolving a broken_lift report toggles in_service on both directions (R6)."""
    recent = (date.today() - timedelta(days=5)).strftime("%Y-%m-%d")
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        base = {
            "edge_id": "E_LIFT_BI",
            "from_node": "N28A_ENT",
            "to_node": "N28_ENT",
            "edge_type": "lift",
            "distance_m": 124.0,
            "stairs": "no",
            "stair_count": 0,
            "ramp": "no",
            "slope_deg": 0.0,
            "width_m": 1.5,
            "surface": "smooth_paved",
            "surface_score": 1.0,
            "kerb": "none",
            "covered": "yes",
            "slippery_when_wet": "no",
            "in_service": True,
            "source": "field_survey",
            "observed_date": recent,
            "verification_status": "verified",
        }
        repository.upsert_edge(conn, base)
        rev = dict(base)
        rev["edge_id"] = "E_LIFT_BI_REV"
        rev["from_node"] = "N28_ENT"
        rev["to_node"] = "N28A_ENT"
        repository.upsert_edge(conn, rev)
        conn.commit()
    finally:
        conn.close()

    submit = client.post(
        "/api/reports",
        json={
            "edge_id": "E_LIFT_BI",
            "location_label": "N28A Lift",
            "issue_type": "broken_lift",
            "description": "Lift is out of service with maintenance sign.",
            "is_temporary": True,
        },
    )
    assert submit.status_code == 201
    report_id = submit.get_json()["report_id"]

    _login_admin(client)
    approve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "approve", "admin_note": "Confirmed lift out of service."},
    )
    assert approve.status_code == 200
    body = approve.get_json()
    assert body["edge_updated"] is True
    assert body["edge_in_service"] is False
    assert body["edge_is_blocked"] is False

    # Verify both directions were marked out of service
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        assert repository.get_edge(conn, "E_LIFT_BI")["in_service"] == 0
        assert repository.get_edge(conn, "E_LIFT_BI_REV")["in_service"] == 0
    finally:
        conn.close()

    # Resolve restores in_service on both directions
    resolve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "resolve", "admin_note": "Lift repaired."},
    )
    assert resolve.status_code == 200
    assert resolve.get_json()["edge_in_service"] is True

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        assert repository.get_edge(conn, "E_LIFT_BI")["in_service"] == 1
        assert repository.get_edge(conn, "E_LIFT_BI_REV")["in_service"] == 1
    finally:
        conn.close()


def test_reject_report_does_not_block_edge(client):
    submit = client.post(
        "/api/reports",
        json={
            "edge_id": "E_RAMP_1",
            "location_label": "Ramp N28A",
            "issue_type": "other",
            "description": "False alarm report for testing rejection.",
            "is_temporary": True,
        },
    )
    report_id = submit.get_json()["report_id"]

    _login_admin(client)
    reject = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "reject", "admin_note": "Walkway is clear."},
    )
    assert reject.status_code == 200
    assert reject.get_json()["report"]["status"] == "rejected"
    assert reject.get_json()["edge_updated"] is False
    assert reject.get_json()["edge_is_blocked"] is False
