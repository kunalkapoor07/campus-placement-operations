from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Role(StrEnum):
    COORDINATOR = "coordinator"
    REVIEWER = "reviewer"


class Stage(StrEnum):
    SUBMITTED = "submitted"
    VERIFIED = "verified"
    SHORTLISTED = "shortlisted"
    INTERVIEW = "interview"
    OFFERED = "offered"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class ReviewState(StrEnum):
    PENDING = "pending"
    NEEDS_CORRECTION = "needs_correction"
    VERIFIED = "verified"
    CLOSED = "closed"  # withdrawn before verification finished


class EventType(StrEnum):
    SUBMITTED = "submitted"
    QUEUED = "queued"
    VERIFIED = "verified"
    RETURNED = "returned"
    RESUBMITTED = "resubmitted"
    STAGE_CHANGED = "stage_changed"


class Channel(StrEnum):
    PORTAL = "portal"
    DEPARTMENT = "department"
    COORDINATOR = "coordinator"


def _enum(cls: type[StrEnum], constraint: str) -> SAEnum:
    """VARCHAR plus CHECK: easier to extend in a migration than a native enum."""
    return SAEnum(
        cls,
        native_enum=False,
        create_constraint=True,
        length=24,
        name=constraint,
        values_callable=lambda e: [member.value for member in e],
    )


class Base(DeclarativeBase):
    type_annotation_map = {datetime: DateTime(timezone=True), date: Date()}  # noqa: RUF012


class DatasetMeta(Base):
    """One row describing the seeded synthetic dataset."""

    __tablename__ = "dataset_meta"
    __table_args__ = (CheckConstraint("id = 1", name="ck_dataset_meta_single_row"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    seed: Mapped[int]
    reference_time: Mapped[datetime]
    semester_start: Mapped[date]
    semester_end: Mapped[date]


class User(Base):
    """Staff. A NULL password hash means the person appears in history but cannot sign in."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    display_name: Mapped[str] = mapped_column(String(80))
    role: Mapped[Role] = mapped_column(_enum(Role, "ck_users_role"))
    password_hash: Mapped[str | None] = mapped_column(String(255))


class UserSession(Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    csrf_token: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime]

    user: Mapped[User] = relationship(lazy="joined")


class Student(Base):
    __tablename__ = "students"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    programme: Mapped[str] = mapped_column(String(60))
    graduation_year: Mapped[int]


class Employer(Base):
    __tablename__ = "employers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    sector: Mapped[str] = mapped_column(String(60))


class Drive(Base):
    __tablename__ = "drives"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    employer_id: Mapped[int] = mapped_column(ForeignKey("employers.id"), index=True)
    role_title: Mapped[str] = mapped_column(String(120))
    drive_date: Mapped[date] = mapped_column(index=True)
    application_deadline: Mapped[datetime]

    employer: Mapped[Employer] = relationship(lazy="joined")


class ImportBatch(Base):
    """The outcome of one confirmed import. The uploaded file itself is never stored."""

    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint(
            "total_rows = saved_rows + duplicate_rows + invalid_rows", name="ck_import_reconciles"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(64), unique=True)
    file_name: Mapped[str] = mapped_column(String(160))
    file_sha256: Mapped[str] = mapped_column(String(64))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]
    total_rows: Mapped[int]
    saved_rows: Mapped[int]
    duplicate_rows: Mapped[int]
    invalid_rows: Mapped[int]

    created_by: Mapped[User] = relationship(lazy="joined")


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("student_id", "drive_id", name="uq_application_student_drive"),
        CheckConstraint(
            "(stage = 'submitted' AND review_state IN ('pending', 'needs_correction'))"
            " OR (stage = 'withdrawn' AND review_state IN ('verified', 'closed'))"
            " OR (stage NOT IN ('submitted', 'withdrawn') AND review_state = 'verified')",
            name="ck_application_stage_review_state",
        ),
        CheckConstraint(
            "(review_state = 'pending') = (queue_entered_at IS NOT NULL)"
            " AND (queue_entered_at IS NULL) = (review_due_at IS NULL)",
            name="ck_application_queue_clock",
        ),
        Index(
            "ix_applications_queue",
            "review_due_at",
            postgresql_where=text("review_state = 'pending'"),
        ),
        Index("ix_applications_drive_stage", "drive_id", "stage"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("students.id"))
    drive_id: Mapped[int] = mapped_column(ForeignKey("drives.id"))
    stage: Mapped[Stage] = mapped_column(_enum(Stage, "ck_applications_stage"))
    review_state: Mapped[ReviewState] = mapped_column(
        _enum(ReviewState, "ck_applications_review_state")
    )
    channel: Mapped[Channel] = mapped_column(_enum(Channel, "ck_applications_channel"))
    submitted_at: Mapped[datetime] = mapped_column(index=True)
    # Set only while the record is in the active verification queue.
    queue_entered_at: Mapped[datetime | None]
    review_due_at: Mapped[datetime | None]
    review_note: Mapped[str | None] = mapped_column(String(300))
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    import_batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"))
    # Optimistic concurrency token: bumped on every change.
    version: Mapped[int] = mapped_column(default=1)

    student: Mapped[Student] = relationship(lazy="joined")
    drive: Mapped[Drive] = relationship(lazy="joined")
    reviewer: Mapped[User | None] = relationship(lazy="joined")
    import_batch: Mapped[ImportBatch | None] = relationship(lazy="select")
    events: Mapped[list["ApplicationEvent"]] = relationship(
        order_by="(ApplicationEvent.occurred_at, ApplicationEvent.id)", lazy="select"
    )


class ApplicationEvent(Base):
    """Append-only history. Reports are computed from this table."""

    __tablename__ = "application_events"
    __table_args__ = (
        Index("ix_events_type_time", "event_type", "occurred_at"),
        Index("ix_events_stage_time", "to_stage", "occurred_at"),
        Index("ix_events_application", "application_id"),
        # A stage is entered at most once, so funnel counts cannot be inflated by a double click.
        Index(
            "uq_events_stage_entered",
            "application_id",
            "to_stage",
            unique=True,
            postgresql_where=text("event_type IN ('submitted', 'verified', 'stage_changed')"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"))
    event_type: Mapped[EventType] = mapped_column(
        _enum(EventType, "ck_application_events_event_type")
    )
    from_stage: Mapped[Stage | None] = mapped_column(
        _enum(Stage, "ck_application_events_from_stage")
    )
    to_stage: Mapped[Stage] = mapped_column(_enum(Stage, "ck_application_events_to_stage"))
    review_state: Mapped[ReviewState] = mapped_column(
        _enum(ReviewState, "ck_application_events_review_state")
    )
    reason: Mapped[str | None] = mapped_column(String(300))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    # Business time (follows the demo clock) and the wall-clock time of the insert.
    occurred_at: Mapped[datetime]
    recorded_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Verification decisions only: business hours from queue entry to the decision.
    turnaround_hours: Mapped[float | None] = mapped_column(Numeric(9, 4, asdecimal=False))

    actor: Mapped[User | None] = relationship(lazy="joined")
