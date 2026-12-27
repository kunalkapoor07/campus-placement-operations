"""Metric definitions. The dashboard, JSON API and CSV exports all call these functions.

docs/metrics.md describes each definition in prose.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlalchemy import Select, and_, func, select
from sqlalchemy.orm import Session

from app.business_time import IST, business_hours_between, day_bounds
from app.models import (
    Application,
    ApplicationEvent,
    Drive,
    Employer,
    EventType,
    ReviewState,
    Stage,
)
from app.schemas import (
    BacklogBucket,
    BacklogReport,
    DriveFunnelRow,
    FunnelReport,
    FunnelStep,
    OfferDriveRow,
    OfferReport,
    TurnaroundReport,
    TurnaroundWeek,
)

FUNNEL = (Stage.SUBMITTED, Stage.VERIFIED, Stage.SHORTLISTED, Stage.INTERVIEW, Stage.OFFERED)
TARGET_HOURS = 48.0


@dataclass(frozen=True)
class Scope:
    start: date
    end: date
    cutoff: datetime
    drive: str | None = None

    def period(self, column) -> list:
        lower, upper = day_bounds(self.start, self.end)
        clauses = [column >= lower, column < upper]
        if self.drive:
            clauses.append(Drive.code == self.drive)
        return clauses


def ratio(part: int, whole: int) -> float | None:
    """None, never zero or an error, when there is nothing to divide by."""
    return round(part / whole, 4) if whole else None


def _steps(counts: dict[Stage, int]) -> list[FunnelStep]:
    steps, previous = [], None
    for stage in FUNNEL:
        count = counts.get(stage, 0)
        steps.append(
            FunnelStep(
                stage=stage,
                count=count,
                share_of_submitted=ratio(count, counts.get(Stage.SUBMITTED, 0)),
                share_of_previous=None if previous is None else ratio(count, previous),
            )
        )
        previous = count
    return steps


def funnel(db: Session, scope: Scope) -> FunnelReport:
    """Cohort: applications submitted in the period. Each step: reached by the cutoff."""
    rows = db.execute(
        select(
            Drive.code,
            Employer.name,
            ApplicationEvent.to_stage,
            func.count(ApplicationEvent.application_id.distinct()),
        )
        .join(Application, Application.id == ApplicationEvent.application_id)
        .join(Drive, Drive.id == Application.drive_id)
        .join(Employer, Employer.id == Drive.employer_id)
        .where(
            *scope.period(Application.submitted_at),
            Application.submitted_at <= scope.cutoff,
            ApplicationEvent.occurred_at <= scope.cutoff,
            ApplicationEvent.to_stage.in_(FUNNEL),
        )
        .group_by(Drive.code, Employer.name, ApplicationEvent.to_stage)
        .order_by(Drive.code)
    ).all()

    totals: dict[Stage, int] = defaultdict(int)
    by_drive: dict[tuple[str, str], dict[Stage, int]] = defaultdict(dict)
    for code, employer, stage, count in rows:
        totals[stage] += count
        by_drive[(code, employer)][stage] = count
    return FunnelReport(
        steps=_steps(totals),
        by_drive=[
            DriveFunnelRow(
                drive=code,
                employer=employer,
                **{stage.value: counts.get(stage, 0) for stage in FUNNEL},
            )
            for (code, employer), counts in by_drive.items()
        ],
    )


def _median_hours():
    return func.percentile_cont(0.5).within_group(ApplicationEvent.turnaround_hours)


def _decisions(scope: Scope, *columns) -> Select:
    return (
        select(*columns)
        .join(Application, Application.id == ApplicationEvent.application_id)
        .join(Drive, Drive.id == Application.drive_id)
        .where(
            *scope.period(ApplicationEvent.occurred_at),
            ApplicationEvent.occurred_at <= scope.cutoff,
            ApplicationEvent.event_type.in_((EventType.VERIFIED, EventType.RETURNED)),
            ApplicationEvent.turnaround_hours.is_not(None),
        )
    )


def turnaround(db: Session, scope: Scope) -> TurnaroundReport:
    """Review decisions made in the period, each measured from its own queue entry."""
    within = func.count().filter(ApplicationEvent.turnaround_hours <= TARGET_HOURS)
    count, median, on_time = db.execute(
        _decisions(scope, func.count(), _median_hours(), within)
    ).one()

    week = func.date_trunc("week", func.timezone("Asia/Kolkata", ApplicationEvent.occurred_at))
    weekly = db.execute(
        _decisions(scope, week, func.count(), _median_hours()).group_by(week).order_by(week)
    ).all()
    return TurnaroundReport(
        decisions=count,
        median_hours=None if median is None else round(median, 2),
        within_target=on_time,
        within_target_share=ratio(on_time, count),
        target_hours=TARGET_HOURS,
        weeks=[
            TurnaroundWeek(week_start=start.date(), decisions=n, median_hours=round(m, 2))
            for start, n, m in weekly
        ],
    )


BUCKETS = (
    ("under_1", "Under 1 business day", 0.0, 24.0, False),
    ("1_to_2", "1 to 2 business days", 24.0, 48.0, False),
    ("over_2", "Over 2, up to 4 business days", 48.0, 96.0, True),
    ("over_4", "Over 4 business days", 96.0, float("inf"), True),
)


def backlog(db: Session, now: datetime, drive: str | None = None) -> BacklogReport:
    """A snapshot of the active queue. It ignores the date range by design."""
    query = (
        select(Application.queue_entered_at)
        .join(Drive, Drive.id == Application.drive_id)
        .where(Application.review_state == ReviewState.PENDING)
    )
    if drive:
        query = query.where(Drive.code == drive)
    ages = [business_hours_between(entered, now) for entered in db.scalars(query)]

    counts = dict.fromkeys((b[0] for b in BUCKETS), 0)
    for age in ages:
        # Upper bounds are inclusive so exactly 48 hours is still on time, matching "overdue".
        key = next(b[0] for b in BUCKETS if age <= b[3])
        counts[key] += 1
    return BacklogReport(
        total=len(ages),
        overdue=sum(counts[b[0]] for b in BUCKETS if b[4]),
        buckets=[
            BacklogBucket(key=key, label=label, count=counts[key], overdue=overdue)
            for key, label, _, _, overdue in BUCKETS
        ],
    )


def offers(db: Session, scope: Scope) -> OfferReport:
    """Offers issued in the period, whenever the application was submitted."""
    withdrawn = (
        select(ApplicationEvent.application_id)
        .where(
            ApplicationEvent.to_stage == Stage.WITHDRAWN,
            ApplicationEvent.from_stage == Stage.OFFERED,
            ApplicationEvent.occurred_at <= scope.cutoff,
        )
        .subquery()
    )
    is_offer = and_(
        ApplicationEvent.to_stage == Stage.OFFERED,
        ApplicationEvent.event_type == EventType.STAGE_CHANGED,
        ApplicationEvent.occurred_at <= scope.cutoff,
    )
    base = (
        select(
            Drive.code,
            Employer.name,
            func.count(),
            func.count(withdrawn.c.application_id),
        )
        .select_from(ApplicationEvent)
        .join(Application, Application.id == ApplicationEvent.application_id)
        .join(Drive, Drive.id == Application.drive_id)
        .join(Employer, Employer.id == Drive.employer_id)
        .outerjoin(withdrawn, withdrawn.c.application_id == Application.id)
        .where(is_offer, *scope.period(ApplicationEvent.occurred_at))
    )
    rows = db.execute(
        base.group_by(Drive.code, Employer.name).order_by(func.count().desc(), Drive.code)
    ).all()
    students = db.scalar(
        select(func.count(Application.student_id.distinct()))
        .select_from(ApplicationEvent)
        .join(Application, Application.id == ApplicationEvent.application_id)
        .join(Drive, Drive.id == Application.drive_id)
        .where(is_offer, *scope.period(ApplicationEvent.occurred_at))
    )
    issued = sum(r[2] for r in rows)
    lost = sum(r[3] for r in rows)
    return OfferReport(
        issued=issued,
        standing=issued - lost,
        withdrawn=lost,
        standing_share=ratio(issued - lost, issued),
        students_with_offer=students or 0,
        by_drive=[
            OfferDriveRow(drive=c, employer=e, issued=n, standing=n - w, withdrawn=w)
            for c, e, n, w in rows
        ],
    )


def default_scope_end(now: datetime) -> date:
    return now.astimezone(IST).date()


def cutoff_from(day: date | None, now: datetime) -> datetime:
    """End of the chosen day in India time, never later than now."""
    if day is None:
        return now
    return min(day_bounds(day, day)[1] - timedelta(microseconds=1), now)
