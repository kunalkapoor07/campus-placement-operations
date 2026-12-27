from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.main import app
from app.models import Application, ApplicationEvent, ReviewState, Role, Stage
from app.workflow import TRANSITIONS, state_label
from tests.conftest import Api, ist


def test_core_progression_records_every_step(world, reviewer, coordinator):
    record = world.application(1)
    assert reviewer.act(record.id, "verify", 1).json()["stage"] == "verified"
    for version, (action, stage) in enumerate(
        [("shortlist", "shortlisted"), ("interview", "interview"), ("offer", "offered")], start=2
    ):
        response = coordinator.act(record.id, action, version)
        assert response.status_code == 200, response.text
        assert response.json()["stage"] == stage

    detail = coordinator.get(f"/api/applications/{record.id}").json()
    assert detail["version"] == 5
    assert [h["to_stage"] for h in detail["history"]] == [
        "submitted", "verified", "shortlisted", "interview", "offered",
    ]  # fmt: skip
    # Each entry starts where the previous one ended.
    for before, after in zip(detail["history"], detail["history"][1:], strict=False):
        assert after["from_stage"] == before["to_stage"]
    assert detail["queue_entered_at"] is None


def test_correction_loop_returns_to_the_queue_with_a_fresh_clock(world, reviewer, coordinator):
    record = world.application(1, submitted=ist(11, 12, 10))
    returned = reviewer.act(record.id, "return_for_correction", 1, "Résumé is out of date.")
    body = returned.json()
    assert body["status_label"] == "Needs correction"
    assert body["history"][-1]["reason"] == "Résumé is out of date."
    assert body["reviewer"] == "Reviewer"
    assert body["overdue"] is False
    assert reviewer.get("/api/verification").json()["total"] == 0
    assert reviewer.get("/api/verification?view=needs_correction").json()["total"] == 1

    requeued = coordinator.act(record.id, "resubmit", 2, "New résumé checked in.").json()
    assert requeued["review_state"] == "pending"
    assert requeued["queue_entered_at"] == requeued["history"][-1]["occurred_at"]
    assert requeued["overdue"] is False


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_return_requires_a_reason(world, reviewer, reason):
    record = world.application(1)
    response = reviewer.act(record.id, "return_for_correction", 1, reason)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "reason_required"


def test_invalid_transition_explains_what_is_possible(world, coordinator):
    record = world.application(1)
    response = coordinator.act(record.id, "offer", 1)
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "invalid_transition"
    assert "Submitted" in error["message"]
    assert error["details"]["available"] == ["Withdraw"]


def test_every_undeclared_transition_is_refused(world, reviewer, coordinator, db):
    """Walk the full state x action grid and compare the server with the table."""
    states = {
        (Stage.SUBMITTED, ReviewState.PENDING),
        (Stage.SUBMITTED, ReviewState.NEEDS_CORRECTION),
        (Stage.WITHDRAWN, ReviewState.CLOSED),
        *((s, ReviewState.VERIFIED) for s in Stage if s is not Stage.SUBMITTED),
    }
    student = 0
    for state in sorted(states):
        for action, rule in TRANSITIONS.items():
            student += 1
            # Reuse students across drives to get enough unique pairs.
            drive = ("DRV-001", "DRV-002", "DRV-003")[student % 3]
            record = world.application(student // 3 + 1, drive)
            record.stage, record.review_state = state
            if state[1] is not ReviewState.PENDING:
                record.queue_entered_at = record.review_due_at = None
            db.commit()
            client = reviewer if rule.roles == {Role.REVIEWER} else coordinator
            response = client.act(record.id, action.value, 1, "Test reason")
            expected = 200 if state in rule.sources else 409
            assert response.status_code == expected, (state, action, response.text)


def test_failed_transition_leaves_no_trace(world, coordinator, db):
    record = world.application(1)
    coordinator.act(record.id, "interview", 1)
    db.expire_all()
    assert db.get(Application, record.id).version == 1
    assert db.scalar(select(func.count()).select_from(ApplicationEvent)) == 1


def test_stale_version_is_a_conflict_with_the_current_state(world, reviewer):
    record = world.application(1)
    reviewer.act(record.id, "verify", 1)
    response = reviewer.act(record.id, "return_for_correction", 1, "Too late")
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "stale_version"
    assert error["details"] == {"current_version": 2, "current_status": "Verified"}


def test_two_simultaneous_decisions_produce_one_winner(world, db):
    record = world.application(1)
    clients = [Api(app).sign_in(Role.REVIEWER) for _ in range(6)]
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda c: c.act(record.id, "verify", 1), clients))
    codes = sorted(r.status_code for r in responses)
    assert codes == [200, 409, 409, 409, 409, 409]
    db.expire_all()
    assert db.get(Application, record.id).version == 2
    assert db.scalar(select(func.count()).select_from(ApplicationEvent)) == 2


def test_documented_table_matches_the_code():
    text = (Path(__file__).parents[2] / "docs" / "workflow.md").read_text(encoding="utf-8")
    for action, rule in TRANSITIONS.items():
        sources = ", ".join(state_label(s) for s in rule.sources)
        if rule.to_review_state is ReviewState.NEEDS_CORRECTION:
            target = "Needs correction"
        else:
            target = rule.to_stage.value.capitalize()
        roles = ", ".join(sorted(r.value.capitalize() for r in rule.roles))
        reason = "Yes" if rule.reason_required else "No"
        row = f"| `{action.value}` | {sources} | {target} | {roles} | {reason} |"
        assert row in text, f"docs/workflow.md is missing: {row}"
