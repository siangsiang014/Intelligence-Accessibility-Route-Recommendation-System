"""Integration tests for barrier reporting and administrator verification lifecycle."""

from __future__ import annotations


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

    # 2. Before admin approval, wheelchair route MUST still be reachable
    before_approval = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "N28",
            "profile": "wheelchair",
            "weather": "clear",
            "query_time": "10:00",
        },
    )
    assert before_approval.get_json()["reachable"] is True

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
    )
    assert while_blocked.get_json()["reachable"] is False
    assert "edge_blocked" in while_blocked.get_json()["blocking_reasons"]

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
