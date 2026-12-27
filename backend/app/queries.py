"""Read-side queries and row mapping shared by several endpoints."""

from datetime import date, datetime
from typing import Literal

from sqlalchemy import Select, case, func, or_, select
from sqlalchemy.orm import Session

from app.business_time import IST, business_hours_between
from app.models import (
    Application,
    ApplicationEvent,
    Drive,
    Employer,
    EventType,
    ReviewState,
    Role,
    Stage,
    Student,
    User,
)
from app.schemas import (
    ActionOption,
    ApplicationDetail,
    ApplicationRow,
    DriveRow,
    DriveStatus,
    HistoryEntry,
)
from app.workflow import TRANSITIONS, available_actions, state_label

QueueView = Literal["pending", "overdue", "needs_correction"]
QueueSort = Literal["oldest", "overdue", "newest"]
DriveFilter = Literal["all", "upcoming", "open", "closed", "completed"]
DriveSort = Literal["date_asc", "date_desc", "applications"]


# --- applications ------------------------------------------------------------


def applications_query() -> Select:
    return (
        select(Application).join(Application.drive).join(Drive.employer).join(Application.student)
    )


def search_clause(term: str):
    """Match IDs or employer. autoescape keeps % and _ literal."""
    term = term.strip()
    clauses = [
        Student.code.icontains(term, autoescape=True),
        Drive.code.icontains(term, autoescape=True),
        Employer.name.icontains(term, autoescape=True),
    ]
    digits = term.upper().removeprefix("APP-")
    if digits.isdecimal() and len(digits) <= 9:
        clauses.append(Application.id == int(digits))
    return or_(*clauses)


def queue_query(view: QueueView, now: datetime) -> Select:
    query = applications_query()
    if view == "needs_correction":
        return query.where(Application.review_state == ReviewState.NEEDS_CORRECTION)
    query = query.where(Application.review_state == ReviewState.PENDING)
    if view == "overdue":
        query = query.where(Application.review_due_at < now)
    return query


def order_queue(query: Select, sort: QueueSort, now: datetime) -> Select:
    if sort == "overdue":
        # Overdue records first and, among those, the drive that happens soonest.
        late = case((Application.review_due_at < now, 0), else_=1)
        return query.order_by(late, Drive.drive_date, Application.queue_entered_at, Application.id)
    since = func.coalesce(Application.queue_entered_at, Application.submitted_at)
    if sort == "newest":
        return query.order_by(since.desc(), Application.id.desc())
    return query.order_by(since, Application.id)


def paginate(db: Session, query: Select, page: int, size: int) -> tuple[list, int]:
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery())) or 0
    items = list(db.scalars(query.offset((page - 1) * size).limit(size)).unique())
    return items, total


def application_row(app: Application, now: datetime) -> ApplicationRow:
    entered = app.queue_entered_at
    return ApplicationRow(
        id=app.id,
        reference=f"APP-{app.id:05d}",
        student=app.student.code,
        programme=app.student.programme,
        drive=app.drive.code,
        employer=app.drive.employer.name,
        role_title=app.drive.role_title,
        drive_date=app.drive.drive_date,
        stage=app.stage,
        review_state=app.review_state,
        status_label=(
            "Pending verification"
            if app.review_state is ReviewState.PENDING
            else state_label((app.stage, app.review_state))
        ),
        submitted_at=app.submitted_at,
        queue_entered_at=entered,
        review_due_at=app.review_due_at,
        overdue=app.review_due_at is not None and app.review_due_at < now,
        age_business_days=(
            None if entered is None else round(business_hours_between(entered, now) / 24, 2)
        ),
        reviewer=app.reviewer.display_name if app.reviewer else None,
    )


_EVENT_TITLES = {
    EventType.SUBMITTED: "Application submitted",
    EventType.QUEUED: "Added to verification queue by import",
    EventType.VERIFIED: "Marked verified",
    EventType.RETURNED: "Returned for correction",
    EventType.RESUBMITTED: "Sent back to verification queue",
}
_STAGE_TITLES = {
    Stage.SHORTLISTED: "Shortlisted",
    Stage.INTERVIEW: "Moved to interview",
    Stage.OFFERED: "Offer recorded",
    Stage.REJECTED: "Rejected",
    Stage.WITHDRAWN: "Withdrawn",
}


def _history(event: ApplicationEvent) -> HistoryEntry:
    if event.actor:
        actor = event.actor.display_name
    else:
        actor = "Student" if event.event_type is EventType.SUBMITTED else "System"
    return HistoryEntry(
        id=event.id,
        event_type=event.event_type,
        title=_EVENT_TITLES.get(event.event_type) or _STAGE_TITLES[event.to_stage],
        from_stage=event.from_stage,
        to_stage=event.to_stage,
        reason=event.reason,
        actor=actor,
        occurred_at=event.occurred_at,
        turnaround_hours=event.turnaround_hours,
    )


def application_detail(app: Application, now: datetime, role: Role | None) -> ApplicationDetail:
    return ApplicationDetail(
        **application_row(app, now).model_dump(),
        channel=app.channel,
        graduation_year=app.student.graduation_year,
        review_note=app.review_note,
        import_file=app.import_batch.file_name if app.import_batch else None,
        version=app.version,
        history=[_history(e) for e in app.events],
        available_actions=[
            ActionOption(
                action=a,
                label=TRANSITIONS[a].label,
                reason_required=TRANSITIONS[a].reason_required,
            )
            for a in available_actions(app, role)
        ],
    )


# --- drives ------------------------------------------------------------------


def drive_status(drive: Drive, now: datetime) -> DriveStatus:
    if drive.application_deadline >= now:
        return "open"
    return "closed" if drive.drive_date >= now.astimezone(IST).date() else "completed"


def drive_filter(status: DriveFilter, now: datetime) -> list:
    today = now.astimezone(IST).date()
    return {
        "all": [],
        "upcoming": [Drive.drive_date >= today],
        "open": [Drive.application_deadline >= now],
        "closed": [Drive.application_deadline < now, Drive.drive_date >= today],
        "completed": [Drive.application_deadline < now, Drive.drive_date < today],
    }[status]


def _milestone(drive: Drive, status: DriveStatus) -> str:
    def short(day: date) -> str:
        return f"{day.day} {day:%b}"

    if status == "open":
        return f"Applications close {short(drive.application_deadline.astimezone(IST).date())}"
    if status == "closed":
        return f"Drive on {short(drive.drive_date)}"
    return f"Held on {short(drive.drive_date)}"


def drives_query():
    count = func.count(Application.id)
    pending = count.filter(Application.review_state == ReviewState.PENDING)
    return (
        select(Drive, count.label("application_count"), pending.label("pending_count"))
        .join(Drive.employer)
        .outerjoin(Application, Application.drive_id == Drive.id)
        .group_by(Drive.id, Employer.id)
    )


def drive_row(drive: Drive, count: int, pending: int, now: datetime) -> DriveRow:
    status = drive_status(drive, now)
    return DriveRow(
        code=drive.code,
        employer=drive.employer.name,
        sector=drive.employer.sector,
        role_title=drive.role_title,
        drive_date=drive.drive_date,
        application_deadline=drive.application_deadline,
        status=status,
        application_count=count,
        pending_count=pending,
        next_milestone=_milestone(drive, status),
    )


def reviewer_names(db: Session) -> list[str]:
    return list(
        db.scalars(
            select(User.display_name)
            .where(User.id.in_(select(Application.reviewer_id).distinct()))
            .order_by(User.display_name)
        )
    )
