from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import csv_import
from app.auth import require_role
from app.clock import current_time
from app.db import get_db
from app.errors import not_found
from app.models import ImportBatch, Role, User
from app.schemas import ImportPreview, ImportResult, PreviewRow, RowErrorOut, SampleFile

router = APIRouter(prefix="/api/imports", tags=["imports"])
SAMPLE_DIR = Path(__file__).resolve().parent.parent / "samples"
SAMPLES = {
    "template.csv": ("Template", "Header row and one example line."),
    "messy_applications.csv": (
        "Messy file",
        "Malformed rows, missing fields, unknown drives and duplicates.",
    ),
    "clean_applications.csv": ("Clean file", "Every row is ready to import."),
    "overlap_applications.csv": (
        "Overlapping file",
        "Half of it repeats the clean file, half is new.",
    ),
}


def _preview(preview: csv_import.Preview, file_name: str) -> ImportPreview:
    status = csv_import.RowStatus
    return ImportPreview(
        file_name=file_name[:160],
        sha256=preview.sha256,
        total=len(preview.rows),
        valid=preview.count(status.VALID),
        duplicate=preview.count(status.DUPLICATE),
        invalid=preview.count(status.INVALID),
        rows=[
            PreviewRow(
                line=r.line,
                student_id=r.student_code,
                drive_id=r.drive_code,
                status=r.status.value,
                errors=[RowErrorOut(field=e.field, message=e.message) for e in r.errors],
            )
            for r in preview.rows
        ],
    )


def _result(batch: ImportBatch, replayed: bool = False) -> ImportResult:
    return ImportResult(
        id=batch.id,
        file_name=batch.file_name,
        created_at=batch.created_at,
        created_by=batch.created_by.display_name,
        total=batch.total_rows,
        saved=batch.saved_rows,
        duplicate=batch.duplicate_rows,
        invalid=batch.invalid_rows,
        replayed=replayed,
    )


def _sample(name: str) -> bytes:
    if name not in SAMPLES:
        raise not_found("Sample file")
    return (SAMPLE_DIR / name).read_bytes()


def _read_upload(file: UploadFile) -> bytes:
    """Read one byte past the limit: enough to reject a large file without loading it."""
    return file.file.read(csv_import.MAX_BYTES + 1)


@router.get("")
def import_history(db: Session = Depends(get_db)) -> list[ImportResult]:
    batches = db.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).limit(50))
    return [_result(b) for b in batches]


@router.get("/samples")
def list_samples() -> list[SampleFile]:
    return [SampleFile(name=n, title=t, description=d) for n, (t, d) in SAMPLES.items()]


@router.get("/samples/{name}")
def download_sample(name: str) -> Response:
    return Response(
        _sample(name),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.get("/samples/{name}/preview")
def preview_sample(name: str, db: Session = Depends(get_db)) -> ImportPreview:
    """The public dry run. A GET on a bundled file, so it runs in a read-only transaction."""
    return _preview(csv_import.validate(db, _sample(name), current_time(db)), name)


@router.post("/preview")
def preview_upload(
    file: Annotated[UploadFile, File()],
    user: User = Depends(require_role(Role.COORDINATOR)),
    db: Session = Depends(get_db),
) -> ImportPreview:
    preview = csv_import.validate(db, _read_upload(file), current_time(db))
    return _preview(preview, file.filename or "upload.csv")


@router.post("", status_code=201)
def commit_import(
    response: Response,
    file: Annotated[UploadFile, File()],
    expected_sha256: Annotated[str, Form(pattern="^[0-9a-f]{64}$")],
    idempotency_key: Annotated[str, Form(min_length=8, max_length=64)],
    user: User = Depends(require_role(Role.COORDINATOR)),
    db: Session = Depends(get_db),
) -> ImportResult:
    batch, replayed = csv_import.commit(
        db,
        content=_read_upload(file),
        file_name=file.filename or "upload.csv",
        expected_sha256=expected_sha256,
        idempotency_key=idempotency_key,
        actor=user,
        now=current_time(db),
    )
    if replayed:
        response.status_code = 200
    return _result(batch, replayed)
