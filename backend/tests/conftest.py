import os

# Set before the app is imported. Tests only ever run against a database named *_test.
os.environ["DATABASE_URL"] = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://placement:placement@localhost:5432/placement_test"
)
os.environ["ENVIRONMENT"] = "test"
os.environ["CLOCK_MODE"] = "demo"

from collections.abc import Iterator
from datetime import date, datetime

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.auth import hash_password, login_throttle
from app.business_time import IST, review_due_at
from app.cli import BACKEND
from app.db import get_engine
from app.main import app
from app.models import (
    Application,
    ApplicationEvent,
    Base,
    Channel,
    DatasetMeta,
    Drive,
    Employer,
    EventType,
    ReviewState,
    Role,
    Stage,
    Student,
    User,
)

NOW = datetime(2026, 11, 18, 11, 0, tzinfo=IST)  # Wednesday
PASSWORD = "local-test-password"
_PASSWORD_HASH = hash_password(PASSWORD)


def ist(month: int, day: int, hour: int = 12, minute: int = 0) -> datetime:
    return datetime(2026, month, day, hour, minute, tzinfo=IST)


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    assert get_engine().url.database.endswith("_test"), "refusing to touch a non-test database"
    with get_engine().begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config(BACKEND / "alembic.ini"), "head")


@pytest.fixture(autouse=True)
def empty_tables(migrated_database) -> None:
    names = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as connection:
        connection.execute(text(f"TRUNCATE {names} RESTART IDENTITY CASCADE"))
    login_throttle._failures.clear()


@pytest.fixture
def db() -> Iterator[Session]:
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session


class World:
    """A small hand-checked dataset with helpers to add applications."""

    def __init__(self, db: Session) -> None:
        self.db = db
        db.add(
            DatasetMeta(
                id=1,
                label="Test data",
                seed=1,
                reference_time=NOW,
                semester_start=date(2026, 8, 3),
                semester_end=date(2026, 12, 18),
            )
        )
        self.staff = {
            role: User(
                username=role.value,
                display_name=role.value.capitalize(),
                role=role,
                password_hash=_PASSWORD_HASH,
            )
            for role in Role
        }
        self.students = [
            Student(code=f"SYN26-{n:04d}", programme="Computing", graduation_year=2027)
            for n in range(1, 41)
        ]
        acme = Employer(name="Quillmere Analytics", sector="Analytics")
        # A hostile name: exports must not let a spreadsheet run it.
        formula = Employer(name='=HYPERLINK("http://x.example")', sector="Test")
        self.drives = {
            "DRV-001": Drive(
                code="DRV-001",
                employer=acme,
                role_title="Data Engineer",
                drive_date=date(2026, 11, 26),
                application_deadline=ist(11, 22, 18),
            ),
            "DRV-002": Drive(
                code="DRV-002",
                employer=formula,
                role_title="Analyst",
                drive_date=date(2026, 9, 10),
                application_deadline=ist(9, 6, 18),
            ),
            "DRV-003": Drive(
                code="DRV-003",
                employer=acme,
                role_title="Designer",
                drive_date=date(2026, 12, 10),
                application_deadline=ist(12, 6, 18),
            ),
        }
        db.add_all([*self.staff.values(), *self.students, *self.drives.values()])
        db.commit()

    def application(
        self, student: int, drive: str = "DRV-001", submitted: datetime | None = None
    ) -> Application:
        submitted = submitted or ist(11, 17, 10)
        app_ = Application(
            student_id=self.students[student - 1].id,
            drive_id=self.drives[drive].id,
            stage=Stage.SUBMITTED,
            review_state=ReviewState.PENDING,
            channel=Channel.PORTAL,
            submitted_at=submitted,
            queue_entered_at=submitted,
            review_due_at=review_due_at(submitted),
            version=1,
        )
        app_.events = [
            ApplicationEvent(
                event_type=EventType.SUBMITTED,
                to_stage=Stage.SUBMITTED,
                review_state=ReviewState.PENDING,
                occurred_at=submitted,
            )
        ]
        self.db.add(app_)
        self.db.commit()
        return app_


@pytest.fixture
def world(db: Session) -> World:
    return World(db)


class Api(TestClient):
    """A client that sends the CSRF header once signed in."""

    def sign_in(self, role: Role) -> "Api":
        response = self.post("/api/session", json={"username": role.value, "password": PASSWORD})
        assert response.status_code == 200, response.text
        self.headers["X-CSRF-Token"] = response.json()["user"]["csrf_token"]
        return self

    def act(self, application_id: int, action: str, version: int, reason: str | None = None):
        return self.post(
            f"/api/applications/{application_id}/actions",
            json={"action": action, "expected_version": version, "reason": reason},
        )


@pytest.fixture
def anonymous(world) -> Api:
    return Api(app)


@pytest.fixture
def coordinator(world) -> Api:
    return Api(app).sign_in(Role.COORDINATOR)


@pytest.fixture
def reviewer(world) -> Api:
    return Api(app).sign_in(Role.REVIEWER)
