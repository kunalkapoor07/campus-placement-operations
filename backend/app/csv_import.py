"""Application CSV import: parse, validate, preview, commit.

Preview and commit share `validate`, so what a coordinator confirms is what gets re-checked.
"""

import csv
import hashlib
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.business_time import IST, review_due_at
from app.errors import AppError
from app.models import (
    Application,
    ApplicationEvent,
    Channel,
    Drive,
    EventType,
    ImportBatch,
    ReviewState,
    Stage,
    Student,
    User,
)

COLUMNS = ("student_id", "drive_id", "submitted_at", "channel", "review_note")
REQUIRED = COLUMNS[:4]
MAX_BYTES = 512 * 1024
MAX_ROWS = 2000
MAX_NOTE = 300
_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")


class RowStatus(StrEnum):
    VALID = "valid"
    DUPLICATE = "duplicate"
    INVALID = "invalid"


@dataclass
class RowError:
    field: str
    message: str


@dataclass
class Row:
    line: int
    student_code: str = ""
    drive_code: str = ""
    submitted_at: datetime | None = None
    channel: Channel | None = None
    review_note: str | None = None
    student_id: int | None = None
    drive_id: int | None = None
    status: RowStatus = RowStatus.VALID
    errors: list[RowError] = field(default_factory=list)

    def fail(self, name: str, message: str) -> None:
        self.status = RowStatus.INVALID
        self.errors.append(RowError(name, message))

    @property
    def pair(self) -> tuple[int, int]:
        assert self.student_id is not None and self.drive_id is not None  # noqa: S101
        return self.student_id, self.drive_id


@dataclass
class Preview:
    sha256: str
    rows: list[Row]

    def count(self, status: RowStatus) -> int:
        return sum(row.status is status for row in self.rows)


def _file_error(message: str, status: int = 422) -> AppError:
    return AppError(status, "csv_file", message)


def _read(content: bytes) -> list[tuple[int, list[str]]]:
    if len(content) > MAX_BYTES:
        raise _file_error(f"The file is larger than {MAX_BYTES // 1024} KB. Split it.", 413)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise _file_error("The file is not UTF-8 text. Export it again as CSV UTF-8.") from exc
    if "\x00" in text:
        raise _file_error("The file contains binary data. Upload a plain CSV file.")
    if not text.strip():
        raise _file_error("The file is empty.")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    records: list[tuple[int, list[str]]] = []
    first_line = 1
    try:
        for record in reader:
            if any(cell.strip() for cell in record):
                records.append((first_line, [cell.strip() for cell in record]))
            first_line = reader.line_num + 1
            if len(records) > MAX_ROWS + 1:
                raise _file_error(f"The file has more than {MAX_ROWS:,} data rows. Split it.", 413)
    except csv.Error as exc:
        raise _file_error(
            f"The CSV could not be read near line {reader.line_num}: check for an unclosed quote."
        ) from exc

    header = tuple(cell.lower() for cell in records[0][1])
    if header != COLUMNS:
        raise _file_error(
            "The header row must be exactly: " + ",".join(COLUMNS) + ". Start from the template."
        )
    if len(records) == 1:
        raise _file_error("The file has a header but no data rows.")
    return records[1:]


def _parse(line: int, cells: list[str], now: datetime) -> Row:
    row = Row(line=line)
    if len(cells) != len(COLUMNS):
        row.student_code = cells[0][:20]
        row.fail("row", f"Expected {len(COLUMNS)} columns but found {len(cells)}.")
        return row

    values = dict(zip(COLUMNS, cells, strict=True))
    row.student_code = values["student_id"].upper()[:40]
    row.drive_code = values["drive_id"].upper()[:40]
    for name in REQUIRED:
        if not values[name]:
            row.fail(name, f"{name} is required.")

    raw_time = values["submitted_at"]
    if raw_time:
        try:
            if not _TIMESTAMP.match(raw_time):
                raise ValueError
            row.submitted_at = datetime.strptime(raw_time, "%Y-%m-%d %H:%M").replace(tzinfo=IST)
        except ValueError:
            row.fail("submitted_at", "Use YYYY-MM-DD HH:MM in India time, e.g. 2026-11-12 14:30.")
        else:
            if row.submitted_at > now:
                row.fail("submitted_at", "The submission time is in the future.")

    raw_channel = values["channel"].lower()
    if raw_channel:
        try:
            row.channel = Channel(raw_channel)
        except ValueError:
            row.fail("channel", "Use one of: " + ", ".join(c.value for c in Channel) + ".")

    if len(values["review_note"]) > MAX_NOTE:
        row.fail("review_note", f"Keep the note under {MAX_NOTE} characters.")
    else:
        row.review_note = values["review_note"] or None
    return row


def validate(db: Session, content: bytes, now: datetime) -> Preview:
    rows = [_parse(line, cells, now) for line, cells in _read(content)]

    student_codes = {r.student_code for r in rows if r.student_code}
    drive_codes = {r.drive_code for r in rows if r.drive_code}
    students = dict(
        db.execute(select(Student.code, Student.id).where(Student.code.in_(student_codes))).all()
    )
    drives = {d.code: d for d in db.scalars(select(Drive).where(Drive.code.in_(drive_codes)))}

    for row in rows:
        if row.errors and row.errors[0].field == "row":
            continue
        row.student_id = students.get(row.student_code)
        if row.student_code and row.student_id is None:
            row.fail("student_id", f"No student “{row.student_code}”. Check the ID.")
        drive = drives.get(row.drive_code)
        if drive is not None:
            row.drive_id = drive.id
            if row.submitted_at and drive.application_deadline < row.submitted_at <= now:
                closed = drive.application_deadline.astimezone(IST)
                row.fail(
                    "submitted_at",
                    f"{drive.code} closed for applications on {closed:%d %b %Y, %H:%M}.",
                )
        elif row.drive_code:
            row.fail("drive_id", f"No drive “{row.drive_code}”. Check the ID on the Drives page.")

    valid = [r for r in rows if r.status is RowStatus.VALID]
    existing = set(
        db.execute(
            select(Application.student_id, Application.drive_id).where(
                tuple_(Application.student_id, Application.drive_id).in_([r.pair for r in valid])
            )
        ).all()
    )
    first_seen: dict[tuple[int, int], int] = {}
    for row in valid:
        if row.pair in existing:
            row.status = RowStatus.DUPLICATE
            row.errors.append(
                RowError("row", "This student already has an application for this drive.")
            )
        elif row.pair in first_seen:
            row.status = RowStatus.DUPLICATE
            row.errors.append(RowError("row", f"Repeats line {first_seen[row.pair]} of this file."))
        else:
            first_seen[row.pair] = row.line
    return Preview(sha256=hashlib.sha256(content).hexdigest(), rows=rows)


def commit(
    db: Session,
    *,
    content: bytes,
    file_name: str,
    expected_sha256: str,
    idempotency_key: str,
    actor: User,
    now: datetime,
) -> tuple[ImportBatch, bool]:
    """Save the valid rows. Returns (batch, replayed).

    Three layers keep a retry harmless: the idempotency key replays the first result, the preview
    check skips known pairs, and the unique constraint settles any race between two imports.
    """
    if hashlib.sha256(content).hexdigest() != expected_sha256:
        raise AppError(
            409, "file_changed", "The file changed after the preview. Preview it again first."
        )
    preview = validate(db, content, now)
    # A fixed lock order: two overlapping imports queue up instead of deadlocking.
    valid = sorted((r for r in preview.rows if r.status is RowStatus.VALID), key=lambda r: r.pair)
    invalid = preview.count(RowStatus.INVALID)

    batch_id = db.scalar(
        insert(ImportBatch)
        .values(
            idempotency_key=idempotency_key,
            file_name=file_name[:160],
            file_sha256=preview.sha256,
            created_by_id=actor.id,
            created_at=now,
            total_rows=len(preview.rows),
            saved_rows=0,
            duplicate_rows=len(preview.rows) - invalid,
            invalid_rows=invalid,
        )
        .on_conflict_do_nothing(index_elements=[ImportBatch.idempotency_key])
        .returning(ImportBatch.id)
    )
    if batch_id is None:
        batch = db.scalar(select(ImportBatch).where(ImportBatch.idempotency_key == idempotency_key))
        if batch is None or batch.created_by_id != actor.id or batch.file_sha256 != preview.sha256:
            raise AppError(409, "key_reused", "This import key was used for a different file.")
        return batch, True

    saved: dict[tuple[int, int], int] = {}
    if valid:
        due = review_due_at(now)
        inserted = db.execute(
            insert(Application)
            .values(
                [
                    {
                        "student_id": r.student_id,
                        "drive_id": r.drive_id,
                        "stage": Stage.SUBMITTED,
                        "review_state": ReviewState.PENDING,
                        "channel": r.channel,
                        "submitted_at": r.submitted_at,
                        "queue_entered_at": now,
                        "review_due_at": due,
                        "review_note": r.review_note,
                        "import_batch_id": batch_id,
                        "version": 1,
                    }
                    for r in valid
                ]
            )
            .on_conflict_do_nothing(constraint="uq_application_student_drive")
            .returning(Application.student_id, Application.drive_id, Application.id)
        )
        saved = {(s, d): app_id for s, d, app_id in inserted}
    if saved:
        events = []
        for row in valid:
            if row.pair not in saved:
                continue
            base = {
                "application_id": saved[row.pair],
                "from_stage": None,
                "to_stage": Stage.SUBMITTED,
                "review_state": ReviewState.PENDING,
                "actor_id": actor.id,
            }
            events.append(
                base
                | {
                    "event_type": EventType.SUBMITTED,
                    "occurred_at": row.submitted_at,
                    "reason": None,
                }
            )
            events.append(
                base
                | {
                    "event_type": EventType.QUEUED,
                    "occurred_at": now,
                    "reason": f"Imported from {file_name[:120]}",
                }
            )
        db.execute(insert(ApplicationEvent), events)

    batch = db.get_one(ImportBatch, batch_id)
    batch.saved_rows = len(saved)
    batch.duplicate_rows = len(preview.rows) - invalid - len(saved)
    db.commit()
    return batch, False
