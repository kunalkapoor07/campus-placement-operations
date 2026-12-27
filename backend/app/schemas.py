from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints

from app.models import Channel, EventType, ReviewState, Role, Stage
from app.workflow import Action

DriveStatus = Literal["open", "closed", "completed"]


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


# --- session -----------------------------------------------------------------


class LoginRequest(BaseModel):
    username: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class CurrentUser(BaseModel):
    username: str
    display_name: str
    role: Role
    csrf_token: str


class SessionInfo(BaseModel):
    user: CurrentUser | None


# --- records -----------------------------------------------------------------


class DriveRow(BaseModel):
    code: str
    employer: str
    sector: str
    role_title: str
    drive_date: date
    application_deadline: datetime
    status: DriveStatus
    application_count: int
    pending_count: int
    next_milestone: str


class StageCount(BaseModel):
    stage: Stage
    count: int


class DriveDetail(DriveRow):
    stage_counts: list[StageCount]


class ApplicationRow(BaseModel):
    id: int
    reference: str
    student: str
    programme: str
    drive: str
    employer: str
    role_title: str
    drive_date: date
    stage: Stage
    review_state: ReviewState
    status_label: str
    submitted_at: datetime
    queue_entered_at: datetime | None
    review_due_at: datetime | None
    overdue: bool
    age_business_days: float | None
    reviewer: str | None


class HistoryEntry(BaseModel):
    id: int
    event_type: EventType
    title: str
    from_stage: Stage | None
    to_stage: Stage
    reason: str | None
    actor: str
    occurred_at: datetime
    turnaround_hours: float | None


class ActionOption(BaseModel):
    action: Action
    label: str
    reason_required: bool


class ApplicationDetail(ApplicationRow):
    channel: Channel
    graduation_year: int
    review_note: str | None
    import_file: str | None
    version: int
    history: list[HistoryEntry]
    available_actions: list[ActionOption]


class ActionRequest(BaseModel):
    action: Action
    expected_version: int
    reason: Annotated[str, StringConstraints(max_length=300)] | None = None


# --- reports -----------------------------------------------------------------


class FunnelStep(BaseModel):
    stage: Stage
    count: int
    share_of_submitted: float | None
    share_of_previous: float | None


class DriveFunnelRow(BaseModel):
    drive: str
    employer: str
    submitted: int
    verified: int
    shortlisted: int
    interview: int
    offered: int


class FunnelReport(BaseModel):
    steps: list[FunnelStep]
    by_drive: list[DriveFunnelRow]


class TurnaroundWeek(BaseModel):
    week_start: date
    decisions: int
    median_hours: float


class TurnaroundReport(BaseModel):
    decisions: int
    median_hours: float | None
    within_target: int
    within_target_share: float | None
    target_hours: float
    weeks: list[TurnaroundWeek]


class BacklogBucket(BaseModel):
    key: str
    label: str
    count: int
    overdue: bool


class BacklogReport(BaseModel):
    total: int
    overdue: int
    buckets: list[BacklogBucket]


class OfferDriveRow(BaseModel):
    drive: str
    employer: str
    issued: int
    standing: int
    withdrawn: int


class OfferReport(BaseModel):
    issued: int
    standing: int
    withdrawn: int
    standing_share: float | None
    students_with_offer: int
    by_drive: list[OfferDriveRow]


class ReportBundle(BaseModel):
    start: date
    end: date
    cutoff: datetime
    drive: str | None
    funnel: FunnelReport
    turnaround: TurnaroundReport
    backlog: BacklogReport
    offers: OfferReport


class Overview(BaseModel):
    start: date
    end: date
    as_of: datetime
    pending_verification: int
    overdue_reviews: int
    upcoming_drives: int
    offers_in_period: int
    queue: list[ApplicationRow]
    deadlines: list[DriveRow]
    funnel: FunnelReport
    turnaround: TurnaroundReport


# --- imports -----------------------------------------------------------------


class RowErrorOut(BaseModel):
    field: str
    message: str


class PreviewRow(BaseModel):
    line: int
    student_id: str
    drive_id: str
    status: Literal["valid", "duplicate", "invalid"]
    errors: list[RowErrorOut]


class ImportPreview(BaseModel):
    file_name: str
    sha256: str
    total: int
    valid: int
    duplicate: int
    invalid: int
    rows: list[PreviewRow]


class ImportResult(BaseModel):
    id: int
    file_name: str
    created_at: datetime
    created_by: str
    total: int
    saved: int
    duplicate: int
    invalid: int
    replayed: bool = False


class SampleFile(BaseModel):
    name: str
    title: str
    description: str


# --- meta --------------------------------------------------------------------


class PeriodPreset(BaseModel):
    key: str
    label: str
    start: date
    end: date


class Highlights(BaseModel):
    overdue_application_id: int | None
    upcoming_drive: str | None


class Meta(BaseModel):
    dataset_label: str
    as_of: datetime
    today: date
    semester_start: date
    semester_end: date
    clock_mode: Literal["demo", "live"]
    presets: list[PeriodPreset]
    drives: list[str]
    reviewers: list[str]
    highlights: Highlights


class Health(BaseModel):
    status: Literal["ok"]
    commit: str
    environment: str


class Readiness(BaseModel):
    status: Literal["ready"]
    database: Literal["ok"]
    migration: str
