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


def test_invalid_report_state_transitions_return_409_and_preserve_edge_state(app, client):
    """Ensure invalid review transitions return 409 and never corrupt edge state."""
    # Pre-block E_RAMP_2 in survey DB to verify resolving a pending report cannot unblock it
    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        repository.set_edge_blocked(conn, "E_RAMP_2", True)
        conn.commit()
    finally:
        conn.close()

    submit = client.post(
        "/api/reports",
        json={
            "edge_id": "E_RAMP_2",
            "location_label": "Ramp 2",
            "issue_type": "blocked",
            "description": "fallen branch blocking ramp",
            "is_temporary": True,
        },
    )
    assert submit.status_code == 201
    report_id = submit.get_json()["report_id"]

    _login_admin(client)

    # 1. Cannot resolve a pending report directly
    premature_resolve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "resolve", "admin_note": "Trying to skip approval"},
    )
    assert premature_resolve.status_code == 409
    assert premature_resolve.get_json()["error"] == "invalid_state_transition"

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        assert repository.get_edge(conn, "E_RAMP_2")["is_blocked"] == 1
    finally:
        conn.close()

    # 2. Approve succeeds; rejecting or re-approving an approved report must fail with 409
    approve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "approve", "admin_note": None},
    )
    assert approve.status_code == 200
    assert approve.get_json()["report"]["admin_note"] == ""

    reject_after_approve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "reject", "admin_note": "Oops"},
    )
    assert reject_after_approve.status_code == 409
    assert reject_after_approve.get_json()["error"] == "invalid_state_transition"

    conn = connect_db(app.config["DATABASE_PATH"])
    try:
        assert repository.get_edge(conn, "E_RAMP_2")["is_blocked"] == 1
    finally:
        conn.close()

    # 3. Resolve succeeds once AND preserves the pre-existing survey block on E_RAMP_2!
    resolve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "resolve", "admin_note": "Cleared"},
    )
    assert resolve.status_code == 200
    assert resolve.get_json()["edge_is_blocked"] is True
    assert (
        client.patch(
            f"/api/admin/reports/{report_id}",
            json={"action": "resolve"},
        ).status_code
        == 409
    )


def test_report_and_admin_null_or_non_string_fields_rejected(client):
    """Ensure JSON null / non-string payloads do not turn into literal 'None' strings."""
    null_label = client.post(
        "/api/reports",
        json={
            "location_label": None,
            "issue_type": "blocked",
            "description": "Valid description here.",
        },
    )
    assert null_label.status_code == 400
    assert "location_label" in null_label.get_json()["details"]

    non_str_desc = client.post(
        "/api/reports",
        json={
            "location_label": "N28 Entrance",
            "issue_type": "blocked",
            "description": ["not", "a", "string", "at", "all"],
        },
    )
    assert non_str_desc.status_code == 400
    assert "description" in non_str_desc.get_json()["details"]

    null_login = client.post(
        "/api/admin/login",
        json={"username": None, "password": None},
    )
    assert null_login.status_code == 400


def test_profile_specific_barrier_report_keeps_pedestrian_open_and_restores_baseline(app, client):
    """Approving an `uncut_kerb` report blocks wheelchair/stroller (R2/R4) without closing pedestrian routing."""
    submit = client.post(
        "/api/reports",
        json={
            "edge_id": "E_RAMP_1",
            "location_label": "N28A Ramp Kerb",
            "issue_type": "uncut_kerb",
            "description": "Temporary kerb lip left uncut after repaving.",
            "is_temporary": True,
        },
    )
    assert submit.status_code == 201
    report_id = submit.get_json()["report_id"]

    _login_admin(client)
    approve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "approve", "admin_note": "Verified uncut kerb."},
    )
    assert approve.status_code == 200
    assert approve.get_json()["edge_is_blocked"] is False

    # Wheelchair is now blocked on E_RAMP_1 (R2) and E_STAIRS (R1)
    wc = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "J_RAMP",
            "profile": "wheelchair",
            "query_time": "10:00",
        },
    ).get_json()
    assert wc["reachable"] is False

    # Regular pedestrian remains able to walk E_RAMP_1
    ped = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "J_RAMP",
            "profile": "pedestrian",
            "query_time": "10:00",
        },
    ).get_json()
    assert ped["reachable"] is True
    assert ped["edge_ids"] == ["E_RAMP_1"]

    # Resolving restores original `kerb='cut'` so wheelchair is reachable again
    resolve = client.patch(
        f"/api/admin/reports/{report_id}",
        json={"action": "resolve", "admin_note": "Kerb ramp restored."},
    )
    assert resolve.status_code == 200
    wc_after = client.post(
        "/api/route",
        json={
            "start": "N28A",
            "destination": "J_RAMP",
            "profile": "wheelchair",
            "query_time": "10:00",
        },
    ).get_json()
    assert wc_after["reachable"] is True


def test_admin_csrf_and_rate_limiting_protections(app, client):
    """Verify cross-origin/form CSRF is blocked (403) and brute-force/spam triggers 429."""
    _login_admin(client)

    # Cross-origin Origin header on mutating admin endpoint -> 403
    cross_origin = client.post(
        "/api/admin/logout",
        headers={"Origin": "https://evil.example"},
    )
    assert cross_origin.status_code == 403
    assert cross_origin.get_json()["error"] == "csrf_origin_mismatch"

    # HTML form Content-Type on mutating admin endpoint -> 403
    form_csrf = client.post(
        "/api/admin/logout",
        data={"x": "1"},
        content_type="application/x-www-form-urlencoded",
    )
    assert form_csrf.status_code == 403
    assert form_csrf.get_json()["error"] == "csrf_blocked"

    assert client.post("/api/admin/logout").status_code == 200

    # Brute-force login rate limit -> 429
    app.config["ADMIN_LOGIN_RATE_LIMIT"] = 3
    for _ in range(3):
        r = client.post(
            "/api/admin/login",
            json={"username": "admin", "password": "wrong"},
        )
        assert r.status_code == 401
    limited_login = client.post(
        "/api/admin/login",
        json={"username": "admin", "password": "wrong"},
    )
    assert limited_login.status_code == 429
    assert limited_login.get_json()["error"] == "rate_limited"

    # Report spam rate limit -> 429
    app.config["REPORT_SUBMIT_RATE_LIMIT"] = 2
    for i in range(2):
        ok = client.post(
            "/api/reports",
            json={
                "location_label": "N28",
                "issue_type": "other",
                "description": f"Valid barrier report #{i}",
            },
        )
        assert ok.status_code == 201
    limited_rep = client.post(
        "/api/reports",
        json={
            "location_label": "N28",
            "issue_type": "other",
            "description": "Spam barrier report over limit",
        },
    )
    assert limited_rep.status_code == 429


