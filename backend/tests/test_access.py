"""The read-only boundary, checked against the API directly rather than through the UI."""

import pytest
from fastapi.routing import APIRoute
from sqlalchemy import func, select, text
from sqlalchemy.exc import InternalError
from sqlalchemy.orm import Session
from starlette.requests import Request

from app.db import get_db
from app.main import app
from app.models import Application, ImportBatch, UserSession
from app.routes import imports, records, reports, session
from tests.conftest import PASSWORD, Api

ROUTERS = (session, records, imports, reports)
WRITES = [
    (method, route.path)
    for module in ROUTERS
    for route in module.router.routes
    if isinstance(route, APIRoute)
    for method in route.methods - {"GET", "HEAD"}
]


def test_there_are_exactly_the_expected_write_routes():
    assert sorted(WRITES) == [
        ("DELETE", "/api/session"),
        ("POST", "/api/applications/{application_id}/actions"),
        ("POST", "/api/imports"),
        ("POST", "/api/imports/preview"),
        ("POST", "/api/session"),
    ]


@pytest.mark.parametrize(("method", "path"), [w for w in WRITES if w != ("POST", "/api/session")])
def test_anonymous_writes_are_refused(world, anonymous, db, method, path):
    record = world.application(1)
    url = path.replace("{application_id}", str(record.id))
    kwargs = (
        {"json": {"action": "verify", "expected_version": 1}}
        if "actions" in path
        else {
            "files": {"file": ("a.csv", b"student_id\n", "text/csv")},
            "data": {"expected_sha256": "0" * 64, "idempotency_key": "anonymous-key"},
        }
        if "imports" in path
        else {}
    )
    response = anonymous.request(method, url, **kwargs)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "sign_in_required"
    db.expire_all()
    assert db.get(Application, record.id).version == 1
    assert db.scalar(select(func.count()).select_from(ImportBatch)) == 0


def test_public_reads_need_no_session(world, anonymous):
    record = world.application(1)
    for path in (
        "/api/meta", "/api/overview", "/api/verification", "/api/drives", "/api/drives/DRV-001",
        "/api/drives/DRV-001/applications", f"/api/applications/{record.id}", "/api/imports",
        "/api/imports/samples", "/api/imports/samples/messy_applications.csv/preview",
        "/api/reports", "/api/reports/funnel.csv", "/healthz", "/readyz",
    ):  # fmt: skip
        assert anonymous.get(path).status_code == 200, path
    detail = anonymous.get(f"/api/applications/{record.id}").json()
    assert detail["available_actions"] == []


def test_get_requests_run_in_a_read_only_transaction(world):
    request = Request({"type": "http", "method": "GET", "headers": []})
    session_ = next(get_db(request))
    assert isinstance(session_, Session)
    with pytest.raises(InternalError, match="read-only transaction"):
        session_.execute(text("UPDATE students SET programme = 'x'"))
    session_.rollback()


def test_reviewer_cannot_do_coordinator_work(world, reviewer, coordinator):
    record = world.application(1)
    assert reviewer.act(record.id, "verify", 1).status_code == 200
    for action in ("shortlist", "reject", "withdraw"):
        response = reviewer.act(record.id, action, 2, "Reason")
        assert response.status_code == 403
        assert "coordinator" in response.json()["error"]["message"]
    upload = {"file": ("a.csv", b"x", "text/csv")}
    assert reviewer.post("/api/imports/preview", files=upload).status_code == 403
    form = {"expected_sha256": "0" * 64, "idempotency_key": "reviewer-key"}
    assert reviewer.post("/api/imports", files=upload, data=form).status_code == 403


def test_coordinator_cannot_verify(world, coordinator):
    record = world.application(1)
    assert coordinator.act(record.id, "verify", 1).status_code == 403
    assert coordinator.act(record.id, "return_for_correction", 1, "x").status_code == 403


def test_offered_actions_match_the_role(world, reviewer, coordinator):
    record = world.application(1)

    def actions(client):
        detail = client.get(f"/api/applications/{record.id}").json()
        return [a["action"] for a in detail["available_actions"]]

    assert actions(reviewer) == ["verify", "return_for_correction"]
    assert actions(coordinator) == ["withdraw"]


def test_write_without_csrf_token_is_refused(world, reviewer):
    record = world.application(1)
    del reviewer.headers["X-CSRF-Token"]
    response = reviewer.act(record.id, "verify", 1)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


def test_bad_sign_in_is_generic_and_throttled(anonymous):
    unknown = anonymous.post("/api/session", json={"username": "nobody", "password": "x"})
    wrong = anonymous.post("/api/session", json={"username": "reviewer", "password": "x"})
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json()
    for _ in range(7):
        anonymous.post("/api/session", json={"username": "reviewer", "password": "x"})
    locked = anonymous.post("/api/session", json={"username": "reviewer", "password": PASSWORD})
    assert locked.status_code == 429


def test_history_only_staff_cannot_sign_in(world, anonymous):
    world.staff["reviewer"].password_hash = None
    world.db.commit()
    response = anonymous.post("/api/session", json={"username": "reviewer", "password": "x"})
    assert response.status_code == 401


def test_sign_out_revokes_the_session(reviewer, db):
    cookie = reviewer.cookies.get("cpo_session")
    stored = db.scalar(select(UserSession.token_hash))
    assert cookie and stored != cookie  # only a digest is stored
    assert reviewer.delete("/api/session").status_code == 200
    replay = Api(app, cookies={"cpo_session": cookie})
    assert replay.get("/api/session").json() == {"user": None}


def test_session_cookie_flags(anonymous):
    response = anonymous.post("/api/session", json={"username": "reviewer", "password": PASSWORD})
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_validation_errors_do_not_echo_the_password(anonymous):
    response = anonymous.post("/api/session", json={"username": "", "password": "hunter2-secret"})
    assert response.status_code == 422
    assert "hunter2" not in response.text


def test_security_headers_and_unknown_api_path(anonymous):
    response = anonymous.get("/api/nope")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
