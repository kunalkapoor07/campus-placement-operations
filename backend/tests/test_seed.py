from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text

from app import seed
from app.business_time import business_hours_between
from app.cli import BACKEND
from app.db import get_engine
from app.main import app
from app.models import Application, ApplicationEvent, Base, ReviewState
from app.workflow import TRANSITIONS

SAMPLES = Path(seed.__file__).parent / "samples"


def test_generator_is_deterministic():
    assert seed.build() == seed.build()


def test_scale_and_periods():
    data = seed.build()
    assert 400 <= len(data.students) <= 600
    assert 15 <= len({d.employer for d in data.drives}) <= 25
    assert 25 <= len(data.drives) <= 40
    august = sum(a.submitted_at.month == 8 for a in data.applications)
    peak = sum(a.submitted_at.month in (9, 10) for a in data.applications)
    assert peak > 4 * august > 0


def test_seeded_histories_obey_the_transition_table():
    allowed = {
        (source, (rule.to_stage, rule.to_review_state))
        for rule in TRANSITIONS.values()
        for source in rule.sources
    }
    for record in seed.build().applications:
        state = None
        for event in record.events:
            target = (event.to_stage, event.review_state)
            if state is None:
                assert target == ("submitted", "pending")
            elif event.review_state is not ReviewState.CLOSED:
                assert (state, target) in allowed, (state, target)
            state = target
        times = [e.at for e in record.events]
        assert times == sorted(times)
        assert times[-1] <= seed.AS_OF


def test_seeding_twice_changes_nothing_and_keeps_staff_edits(db):
    first = seed.load(db)
    assert first["applications"] == len(seed.build().applications)
    record = db.scalar(select(Application).where(Application.review_state == "pending").limit(1))
    record.review_note = "Edited by staff"
    db.commit()

    assert seed.load(db) == {"students": 0, "drives": 0, "applications": 0, "events": 0}
    db.expire_all()
    assert db.get(Application, record.id).review_note == "Edited by staff"
    events = db.scalar(select(func.count()).select_from(ApplicationEvent))
    assert events == first["events"]


def test_seeded_demo_has_the_promised_scenarios(db):
    seed.load(db)
    client = TestClient(app)
    meta = client.get("/api/meta").json()
    overdue = client.get(f"/api/applications/{meta['highlights']['overdue_application_id']}")
    assert overdue.json()["overdue"] is True
    assert client.get("/api/drives/DRV-031").json()["application_count"] == 0
    busy = client.get(f"/api/drives/{meta['highlights']['upcoming_drive']}").json()
    assert busy["status"] != "completed" and busy["application_count"] >= 100
    # A resolved review: returned, corrected, then verified.
    resolved = db.scalar(
        select(func.count())
        .select_from(ApplicationEvent)
        .where(ApplicationEvent.event_type == "resubmitted")
    )
    assert resolved > 0

    empty = next(p for p in meta["presets"] if p["key"] == "before")
    body = client.get("/api/reports", params={"from": empty["start"], "to": empty["end"]}).json()
    assert body["funnel"]["steps"][0]["count"] == 0


def test_stored_due_dates_match_elapsed_business_time(db):
    seed.load(db)
    pending = db.scalars(select(Application).where(Application.review_state == "pending")).all()
    assert pending
    for record in pending:
        late = business_hours_between(record.queue_entered_at, seed.AS_OF) > 48
        assert (record.review_due_at < seed.AS_OF) is late


def test_committed_samples_match_the_generator():
    for name, content in seed.build_samples(seed.build()).items():
        assert (SAMPLES / name).read_text(encoding="utf-8") == content, (
            f"run: app.cli samples ({name})"
        )


def test_samples_preview_as_described(db):
    seed.load(db)
    client = TestClient(app)

    def preview(name):
        body = client.get(f"/api/imports/samples/{name}/preview").json()
        return body["total"], body["valid"], body["duplicate"], body["invalid"]

    assert preview("template.csv")[3] == 0
    assert preview("clean_applications.csv") == (40, 40, 0, 0)
    assert preview("overlap_applications.csv") == (40, 40, 0, 0)  # overlaps once clean is imported
    assert preview("messy_applications.csv") == (26, 12, 2, 12)


def test_migration_round_trip_from_empty():
    config = Config(BACKEND / "alembic.ini")
    command.downgrade(config, "base")
    with get_engine().connect() as connection:
        tables = connection.scalar(
            text(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_name <> 'alembic_version'"
            )
        )
        assert tables == 0
    command.upgrade(config, "head")
    command.check(config)
    with get_engine().connect() as connection:
        for table in Base.metadata.sorted_tables:
            assert connection.scalar(select(func.count()).select_from(table)) == 0
