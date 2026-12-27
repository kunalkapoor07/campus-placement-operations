from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import queries, workflow
from app.auth import optional_user, require_staff
from app.business_time import IST
from app.clock import current_time
from app.config import get_settings
from app.db import get_db
from app.errors import not_found
from app.models import Application, DatasetMeta, Drive, ReviewState, Stage, User, UserSession
from app.schemas import (
    ActionRequest,
    ApplicationDetail,
    ApplicationRow,
    DriveDetail,
    DriveRow,
    Highlights,
    Meta,
    Page,
    PeriodPreset,
    StageCount,
)

router = APIRouter(prefix="/api", tags=["records"])
PageNumber = Annotated[int, Query(ge=1, le=10_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str, Query(max_length=60)]


@router.get("/meta")
def meta(db: Session = Depends(get_db)) -> Meta:
    now = current_time(db)
    today = now.astimezone(IST).date()
    dataset = db.scalar(select(DatasetMeta))
    start = dataset.semester_start if dataset else date(today.year, 1, 1)
    end = dataset.semester_end if dataset else date(today.year, 12, 31)

    presets = [PeriodPreset(key="semester", label="Semester to date", start=start, end=today)]
    if dataset:
        year = start.year
        presets += [
            PeriodPreset(
                key="opening",
                label="Opening phase (Aug)",
                start=start,
                end=date(year, 8, 31),
            ),
            PeriodPreset(
                key="peak",
                label="Peak phase (Sep–Oct)",
                start=date(year, 9, 1),
                end=date(year, 10, 31),
            ),
            PeriodPreset(key="month", label="November to date", start=date(year, 11, 1), end=today),
            PeriodPreset(
                key="before",
                label="July (before season)",
                start=date(year, 7, 1),
                end=date(year, 7, 31),
            ),
        ]

    overdue = db.scalar(
        queries.order_queue(queries.queue_query("overdue", now), "oldest", now).limit(1)
    )
    busiest = db.execute(
        queries.drives_query()
        .where(*queries.drive_filter("upcoming", now))
        .order_by(func.count(Application.id).desc(), Drive.code)
        .limit(1)
    ).first()
    return Meta(
        dataset_label=dataset.label if dataset else "No dataset loaded",
        as_of=now,
        today=today,
        semester_start=start,
        semester_end=end,
        clock_mode=get_settings().clock_mode,
        presets=presets,
        drives=list(db.scalars(select(Drive.code).order_by(Drive.code))),
        reviewers=queries.reviewer_names(db),
        highlights=Highlights(
            overdue_application_id=overdue.id if overdue else None,
            upcoming_drive=busiest[0].code if busiest else None,
        ),
    )


@router.get("/verification")
def verification_queue(
    db: Session = Depends(get_db),
    view: queries.QueueView = "pending",
    search: Search = "",
    drive: str | None = None,
    reviewer: str | None = None,
    sort: queries.QueueSort = "overdue",
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[ApplicationRow]:
    now = current_time(db)
    query = queries.queue_query(view, now)
    if search.strip():
        query = query.where(queries.search_clause(search))
    if drive:
        query = query.where(Drive.code == drive)
    if reviewer == "unassigned":
        query = query.where(Application.reviewer_id.is_(None))
    elif reviewer:
        query = query.where(Application.reviewer.has(User.display_name == reviewer))
    items, total = queries.paginate(db, queries.order_queue(query, sort, now), page, page_size)
    return Page(
        items=[queries.application_row(a, now) for a in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/drives")
def list_drives(
    db: Session = Depends(get_db),
    status: queries.DriveFilter = "all",
    search: Search = "",
    sort: queries.DriveSort = "date_desc",
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[DriveRow]:
    now = current_time(db)
    query = queries.drives_query().where(*queries.drive_filter(status, now))
    if search.strip():
        term = search.strip()
        query = query.where(
            Drive.code.icontains(term, autoescape=True)
            | Drive.role_title.icontains(term, autoescape=True)
            | Drive.employer.has(queries.Employer.name.icontains(term, autoescape=True))
        )
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    order = {
        "date_asc": (Drive.drive_date, Drive.code),
        "date_desc": (Drive.drive_date.desc(), Drive.code),
        "applications": (func.count(Application.id).desc(), Drive.code),
    }[sort]
    rows = db.execute(query.order_by(*order).offset((page - 1) * page_size).limit(page_size))
    return Page(
        items=[queries.drive_row(d, n, p, now) for d, n, p in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/drives/{code}")
def drive_detail(code: str, db: Session = Depends(get_db)) -> DriveDetail:
    now = current_time(db)
    row = db.execute(queries.drives_query().where(Drive.code == code.upper())).first()
    if row is None:
        raise not_found(f"Drive {code[:20]}")
    drive, count, pending = row
    counts = dict(
        db.execute(
            select(Application.stage, func.count())
            .where(Application.drive_id == drive.id)
            .group_by(Application.stage)
        ).all()
    )
    return DriveDetail(
        **queries.drive_row(drive, count, pending, now).model_dump(),
        stage_counts=[StageCount(stage=s, count=counts.get(s, 0)) for s in Stage],
    )


@router.get("/drives/{code}/applications")
def drive_applications(
    code: str,
    db: Session = Depends(get_db),
    stage: Stage | None = None,
    needs_correction: bool = False,
    search: Search = "",
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[ApplicationRow]:
    now = current_time(db)
    query = queries.applications_query().where(Drive.code == code.upper())
    if stage:
        query = query.where(Application.stage == stage)
    if needs_correction:
        query = query.where(Application.review_state == ReviewState.NEEDS_CORRECTION)
    if search.strip():
        query = query.where(queries.search_clause(search))
    items, total = queries.paginate(
        db, query.order_by(Application.submitted_at.desc(), Application.id.desc()), page, page_size
    )
    return Page(
        items=[queries.application_row(a, now) for a in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/applications/{application_id}")
def application_detail(
    application_id: int,
    db: Session = Depends(get_db),
    user: User | None = Depends(optional_user),
) -> ApplicationDetail:
    application = db.get(Application, application_id) if application_id < 2**31 else None
    if application is None:
        raise not_found("Application")
    return queries.application_detail(application, current_time(db), user.role if user else None)


@router.post("/applications/{application_id}/actions")
def act_on_application(
    application_id: int,
    body: ActionRequest,
    session: UserSession = Depends(require_staff),
    db: Session = Depends(get_db),
) -> ApplicationDetail:
    """Role checks live in the transition table, next to the states they guard."""
    if application_id >= 2**31:
        raise not_found("Application")
    now = current_time(db)
    actor = session.user
    application = workflow.apply_action(
        db,
        application_id=application_id,
        action=body.action,
        expected_version=body.expected_version,
        reason=body.reason,
        actor=actor,
        now=now,
    )
    return queries.application_detail(application, now, actor.role)
