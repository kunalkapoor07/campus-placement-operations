import hashlib
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import func, select

from app.csv_export import safe_cell
from app.csv_import import MAX_BYTES, MAX_ROWS
from app.main import app
from app.models import Application, ApplicationEvent, ImportBatch, Role
from tests.conftest import Api

HEADER = "student_id,drive_id,submitted_at,channel,review_note"
AT = "2026-11-17 10:00"


def line(student: int, drive: str = "DRV-001", at: str = AT, channel: str = "portal") -> str:
    return f"SYN26-{student:04d},{drive},{at},{channel},"


def csv_bytes(*lines: str, header: str = HEADER) -> bytes:
    return "\n".join([header, *lines]).encode()


def preview(client: Api, content: bytes):
    return client.post("/api/imports/preview", files={"file": ("rows.csv", content, "text/csv")})


def commit(client: Api, content: bytes, key: str, sha: str | None = None):
    return client.post(
        "/api/imports",
        files={"file": ("rows.csv", content, "text/csv")},
        data={
            "expected_sha256": sha or hashlib.sha256(content).hexdigest(),
            "idempotency_key": key,
        },
    )


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_clean_file_previews_then_saves_everything(coordinator, db):
    content = csv_bytes(*(line(n) for n in range(1, 6)))
    summary = preview(coordinator, content).json()
    assert (summary["total"], summary["valid"]) == (5, 5)
    assert count(db, Application) == 0  # a preview saves nothing

    result = commit(coordinator, content, "clean-key-1")
    assert result.status_code == 201
    assert result.json()["saved"] == 5
    assert count(db, Application) == 5
    assert count(db, ApplicationEvent) == 10  # submitted + queued for each
    record = db.scalar(select(Application))
    # The review clock starts at import, not at the student's submission time.
    assert record.queue_entered_at > record.submitted_at


def test_each_problem_gets_an_actionable_row_error(world, coordinator):
    world.application(9)
    content = csv_bytes(
        line(1),
        ",DRV-001," + AT + ",portal,",
        line(2, "DRV-999"),
        line(3, at="17/11/2026"),
        line(4, at="2026-12-25 10:00"),
        line(5, channel="walk-in"),
        line(6, "DRV-002"),
        "SYN26-0007,DRV-001",
        line(8) + ",extra",
        line(1),
        line(9),
        "SYN26-9999,DRV-001," + AT + ",portal,",
        f"SYN26-0010,DRV-001,{AT},portal,{'x' * 301}",
        "SYN26-0011,DRV-001,2026-02-30 10:00,portal,",
    )
    body = preview(coordinator, content).json()
    got = {r["line"]: (r["status"], [e["field"] for e in r["errors"]]) for r in body["rows"]}
    assert got == {
        2: ("valid", []),
        3: ("invalid", ["student_id"]),
        4: ("invalid", ["drive_id"]),
        5: ("invalid", ["submitted_at"]),
        6: ("invalid", ["submitted_at"]),
        7: ("invalid", ["channel"]),
        8: ("invalid", ["submitted_at"]),  # after that drive's deadline
        9: ("invalid", ["row"]),
        10: ("invalid", ["row"]),
        11: ("duplicate", ["row"]),
        12: ("duplicate", ["row"]),
        13: ("invalid", ["student_id"]),
        14: ("invalid", ["review_note"]),
        15: ("invalid", ["submitted_at"]),
    }
    assert body["valid"] + body["duplicate"] + body["invalid"] == body["total"] == 14
    messages = {r["line"]: r["errors"][0]["message"] for r in body["rows"] if r["errors"]}
    assert messages[11] == "Repeats line 2 of this file."
    assert "closed for applications on 06 Sep 2026" in messages[8]


def test_mixed_file_saves_only_valid_rows(coordinator, db):
    content = csv_bytes(line(1), line(2, "DRV-999"), line(1), line(3))
    result = commit(coordinator, content, "mixed-key-1").json()
    assert (result["saved"], result["duplicate"], result["invalid"]) == (2, 1, 1)
    assert count(db, Application) == 2


def test_retry_with_the_same_key_replays_the_first_result(coordinator, db):
    content = csv_bytes(line(1), line(2))
    first = commit(coordinator, content, "retry-key-1")
    second = commit(coordinator, content, "retry-key-1")
    assert (first.status_code, second.status_code) == (201, 200)
    assert second.json() == first.json() | {"replayed": True}
    assert count(db, ImportBatch) == 1
    assert count(db, Application) == 2


def test_reuploading_the_same_file_saves_nothing_new(coordinator, db):
    content = csv_bytes(line(1), line(2))
    commit(coordinator, content, "upload-key-1")
    again = commit(coordinator, content, "upload-key-2").json()
    assert (again["saved"], again["duplicate"]) == (0, 2)
    assert count(db, Application) == 2
    assert count(db, ApplicationEvent) == 4


def test_overlapping_import_saves_only_the_new_part(coordinator, db):
    commit(coordinator, csv_bytes(*(line(n) for n in range(1, 11))), "overlap-key-1")
    result = commit(coordinator, csv_bytes(*(line(n) for n in range(6, 16))), "overlap-key-2")
    assert (result.json()["saved"], result.json()["duplicate"]) == (5, 5)
    assert count(db, Application) == 15


def test_simultaneous_overlapping_imports_never_duplicate_or_deadlock(world, db):
    clients = [Api(app).sign_in(Role.COORDINATOR) for _ in range(4)]
    # Opposite row orders would deadlock if inserts were not sorted first.
    ranges = [range(1, 31), range(40, 10, -1), range(30, 0, -1), range(11, 41)]
    files = [csv_bytes(*(line(n) for n in r)) for r in ranges]
    with ThreadPoolExecutor(4) as pool:
        futures = [
            pool.submit(commit, c, f, f"parallel-key-{i}")
            for i, (c, f) in enumerate(zip(clients, files, strict=True))
        ]
        results = [f.result() for f in futures]
    assert [r.status_code for r in results] == [201] * 4
    assert sum(r.json()["saved"] for r in results) == 40
    assert all(r.json()["saved"] + r.json()["duplicate"] == 30 for r in results)
    assert count(db, Application) == 40
    assert count(db, ApplicationEvent) == 80


def test_simultaneous_retries_with_one_key_save_once(world, db):
    clients = [Api(app).sign_in(Role.COORDINATOR) for _ in range(4)]
    content = csv_bytes(line(1), line(2))
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda c: commit(c, content, "same-key-1"), clients))
    assert sorted(r.status_code for r in results) == [200, 200, 200, 201]
    assert {r.json()["saved"] for r in results} == {2}
    assert count(db, ImportBatch) == 1


def test_commit_refuses_a_file_that_was_not_previewed(coordinator, db):
    response = commit(coordinator, csv_bytes(line(1)), "changed-key-1", sha="0" * 64)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "file_changed"
    commit(coordinator, csv_bytes(line(1)), "reused-key-1")
    reused = commit(coordinator, csv_bytes(line(2)), "reused-key-1")
    assert reused.json()["error"]["code"] == "key_reused"
    assert count(db, Application) == 1


@pytest.mark.parametrize(
    ("content", "status", "fragment"),
    [
        (b"", 422, "empty"),
        (b"\xff\xfe\x00bad", 422, "UTF-8"),
        (csv_bytes("\x00"), 422, "binary"),
        (csv_bytes(line(1), header="student,drive"), 422, "header row must be exactly"),
        (csv_bytes(), 422, "no data rows"),
        (csv_bytes('"unclosed'), 422, "unclosed quote"),
        (b"x" * (MAX_BYTES + 1), 413, "larger than"),
        (b"x" * (MAX_BYTES * 3), 413, "limited to"),
        (csv_bytes(*[line(1)] * (MAX_ROWS + 1)), 413, "more than"),
    ],
)
def test_unusable_files_are_rejected_with_a_reason(coordinator, content, status, fragment):
    response = preview(coordinator, content)
    assert response.status_code == status, response.text
    assert fragment in response.json()["error"]["message"]


def test_excel_style_files_are_accepted(coordinator):
    text = f'{HEADER}\r\n{line(1)}\r\n\r\nsyn26-0002, drv-001 ,{AT},PORTAL,"Line one\nline two"\r\n'
    body = preview(coordinator, b"\xef\xbb\xbf" + text.encode()).json()
    assert (body["total"], body["valid"]) == (2, 2)
    assert [r["line"] for r in body["rows"]] == [2, 4]


@pytest.mark.parametrize(
    ("raw", "safe"),
    [
        ("=1+1", "'=1+1"),
        ("+91", "'+91"),
        ("-2", "'-2"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\t=1", "'\t=1"),
        ("  =1", "'  =1"),
        ("Data Engineer", "Data Engineer"),
        (-2, -2),
        (None, ""),
    ],
)
def test_formula_prefixes_are_neutralised(raw, safe):
    assert safe_cell(raw) == safe
