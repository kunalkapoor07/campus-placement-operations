from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import queries, reports
from app.business_time import IST
from app.clock import current_time
from app.csv_export import to_csv
from app.db import get_db
from app.errors import AppError, not_found
from app.models import Application, DatasetMeta, Drive, ReviewState
from app.reports import Scope
from app.schemas import Overview, ReportBundle

router = APIRouter(prefix="/api", tags=["reports"])


def report_scope(
    db: Session = Depends(get_db),
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    cutoff: date | None = None,
    drive: str | None = None,
) -> Scope:
    now = current_time(db)
    end = end or reports.default_scope_end(now)
    if start is None:
        start = db.scalar(select(DatasetMeta.semester_start)) or end.replace(month=1, day=1)
    if start > end:
        raise AppError(422, "invalid_range", "The start date must be on or before the end date.")
    if start.year < 2000 or end.year > 2100:
        raise AppError(422, "invalid_range", "Choose dates between 2000 and 2100.")
    if cutoff and not 2000 <= cutoff.year <= 2100:
        raise AppError(422, "invalid_range", "Choose a cutoff between 2000 and 2100.")
    if drive and not db.scalar(select(Drive.id).where(Drive.code == drive)):
        raise not_found(f"Drive {drive[:20]}")
    return Scope(start=start, end=end, cutoff=reports.cutoff_from(cutoff, now), drive=drive)


@router.get("/overview")
def overview(scope: Scope = Depends(report_scope), db: Session = Depends(get_db)) -> Overview:
    now = current_time(db)
    pending = Application.review_state == ReviewState.PENDING
    pending_count, overdue_count = db.execute(
        select(func.count(), func.count().filter(Application.review_due_at < now)).where(pending)
    ).one()
    upcoming = db.scalar(select(func.count(Drive.id)).where(*queries.drive_filter("upcoming", now)))
    queue = db.scalars(
        queries.order_queue(queries.queue_query("pending", now), "overdue", now).limit(6)
    ).unique()
    deadlines = db.execute(
        queries.drives_query()
        .where(*queries.drive_filter("open", now))
        .order_by(Drive.application_deadline, Drive.code)
        .limit(5)
    )
    return Overview(
        start=scope.start,
        end=scope.end,
        as_of=now,
        pending_verification=pending_count,
        overdue_reviews=overdue_count,
        upcoming_drives=upcoming or 0,
        offers_in_period=reports.offers(db, scope).issued,
        queue=[queries.application_row(a, now) for a in queue],
        deadlines=[queries.drive_row(d, n, p, now) for d, n, p in deadlines],
        funnel=reports.funnel(db, scope),
        turnaround=reports.turnaround(db, scope),
    )


@router.get("/reports")
def report_bundle(
    scope: Scope = Depends(report_scope), db: Session = Depends(get_db)
) -> ReportBundle:
    return ReportBundle(
        start=scope.start,
        end=scope.end,
        cutoff=scope.cutoff,
        drive=scope.drive,
        funnel=reports.funnel(db, scope),
        turnaround=reports.turnaround(db, scope),
        backlog=reports.backlog(db, current_time(db), scope.drive),
        offers=reports.offers(db, scope),
    )


ExportName = Literal["funnel", "turnaround", "backlog", "offers"]


@router.get("/reports/{name}.csv")
def export_report(
    name: ExportName, scope: Scope = Depends(report_scope), db: Session = Depends(get_db)
) -> Response:
    """Aggregate exports built from the same functions as the dashboard, so totals reconcile."""
    period = (scope.start.isoformat(), scope.end.isoformat())
    cutoff = scope.cutoff.astimezone(IST).isoformat(timespec="seconds")
    if name == "funnel":
        header = ["period_start", "period_end", "reporting_cutoff", "drive_id", "employer"]
        header += ["stage_order", "stage", "applications"]
        body = [
            [*period, cutoff, row.drive, row.employer, order, stage.value, getattr(row, stage)]
            for row in reports.funnel(db, scope).by_drive
            for order, stage in enumerate(reports.FUNNEL, start=1)
        ]
    elif name == "turnaround":
        report = reports.turnaround(db, scope)
        header = ["period_start", "period_end", "reporting_cutoff", "drive_id", "scope"]
        header += ["week_start", "decisions", "median_business_hours"]
        lead = [*period, cutoff, scope.drive or "all"]
        body = [[*lead, "period", None, report.decisions, report.median_hours]]
        body += [
            [*lead, "week", w.week_start.isoformat(), w.decisions, w.median_hours]
            for w in report.weeks
        ]
    elif name == "backlog":
        now = current_time(db)
        header = ["snapshot_at", "drive_id", "age_bucket", "overdue", "applications"]
        stamp = now.astimezone(IST).isoformat(timespec="seconds")
        body = [
            [stamp, scope.drive or "all", b.label, "yes" if b.overdue else "no", b.count]
            for b in reports.backlog(db, now, scope.drive).buckets
        ]
    else:
        header = ["period_start", "period_end", "reporting_cutoff", "drive_id", "employer"]
        header += ["offers_issued", "offers_standing", "offers_withdrawn"]
        body = [
            [*period, cutoff, r.drive, r.employer, r.issued, r.standing, r.withdrawn]
            for r in reports.offers(db, scope).by_drive
        ]
    filename = f"synthetic_{name}_{period[0]}_{period[1]}.csv"
    return Response(
        to_csv(header, body),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
