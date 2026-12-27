"""Deterministic synthetic dataset for one fictional semester.

`build()` is pure: the same seed always yields the same records. `load()` inserts them by natural
key and skips anything that already exists, so running it again never overwrites staff edits.
"""

import csv
import io
import random
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.business_time import (
    IST,
    add_business_time,
    business_hours_between,
    is_business_day,
    review_due_at,
)
from app.csv_import import COLUMNS
from app.models import (
    Application,
    ApplicationEvent,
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

SEED = 20260803
LABEL = "Synthetic demo dataset, Autumn 2026"
SEMESTER = (date(2026, 8, 3), date(2026, 12, 18))
AS_OF = datetime(2026, 11, 18, 11, 0, tzinfo=IST)  # a Wednesday

PROGRAMMES = (
    "Computing", "Data Science", "Electrical Systems", "Mechanical Design",
    "Civil Infrastructure", "Materials", "Applied Mathematics", "Management Studies",
)  # fmt: skip

# Invented names. Any resemblance to a real organisation is accidental.
EMPLOYERS = (
    ("Quillmere Analytics", "Analytics"),
    ("Tessavale Robotics", "Manufacturing"),
    ("Brindlecove Software", "Software"),
    ("Ostrelane Energy", "Energy"),
    ("Fennimarsh Logistics", "Logistics"),
    ("Caldrivane Systems", "Software"),
    ("Pellworth Materials Lab", "Materials"),
    ("Junoverge Finance", "Financial services"),
    ("Marrowfen Infrastructure", "Infrastructure"),
    ("Skerrivoe Networks", "Telecom"),
    ("Tindlebrook Consulting", "Consulting"),
    ("Wrenhallow Health Tech", "Healthcare"),
    ("Umberquay Semiconductors", "Electronics"),
    ("Larkspindle Studios", "Design"),
    ("Dovetarn Mobility", "Automotive"),
    ("Greyfathom Security", "Software"),
    ("Hollinmere Foods", "Consumer goods"),
    ("Ambervault Data", "Analytics"),
    ("Nettlecombe Aerospace", "Aerospace"),
    ("Thistlewick Retail Labs", "Retail"),
)

# (drive date, applicants, role). Employer cycles through the list above.
# August is a small opening phase, September and October are the peak.
DRIVES = (
    (date(2026, 8, 21), 34, "Graduate Analyst"),
    (date(2026, 8, 25), 28, "Robotics Trainee Engineer"),
    (date(2026, 8, 28), 41, "Software Engineer I"),
    (date(2026, 8, 31), 22, "Energy Systems Associate"),
    (date(2026, 9, 8), 64, "Operations Planner"),
    (date(2026, 9, 11), 88, "Backend Engineer"),
    (date(2026, 9, 15), 52, "Materials Research Associate"),
    (date(2026, 9, 18), 96, "Risk Analyst"),
    (date(2026, 9, 22), 58, "Site Engineer"),
    (date(2026, 9, 25), 74, "Network Engineer"),
    (date(2026, 9, 29), 90, "Associate Consultant"),
    (date(2026, 10, 1), 61, "Clinical Data Associate"),
    (date(2026, 10, 6), 83, "Verification Engineer"),
    (date(2026, 10, 8), 47, "Product Designer"),
    (date(2026, 10, 13), 79, "Vehicle Systems Engineer"),
    (date(2026, 10, 16), 92, "Security Analyst"),
    (date(2026, 10, 20), 55, "Supply Chain Associate"),
    (date(2026, 10, 23), 98, "Data Engineer"),
    (date(2026, 10, 27), 66, "Avionics Trainee"),
    (date(2026, 10, 30), 71, "Merchandising Analyst"),
    (date(2026, 11, 5), 77, "Machine Learning Associate"),
    (date(2026, 11, 10), 59, "Controls Engineer"),
    (date(2026, 11, 13), 84, "Platform Engineer"),
    (date(2026, 11, 19), 63, "Grid Analyst"),
    (date(2026, 11, 20), 72, "Fulfilment Analyst"),
    (date(2026, 11, 24), 128, "Full Stack Engineer"),  # busy upcoming drive
    (date(2026, 11, 26), 54, "Process Engineer"),
    (date(2026, 11, 30), 48, "Quantitative Analyst"),
    (date(2026, 12, 3), 37, "Structural Engineer"),
    (date(2026, 12, 8), 26, "Field Engineer"),
    (date(2026, 12, 14), 0, "Strategy Associate"),  # deliberately has no applications
)

REVIEWERS = ("Reviewer North", "Reviewer East", "Reviewer West")
COORDINATOR = "Coordinator Demo"

RETURN_REASONS = (
    "Résumé file name does not match the student ID.",
    "Project dates on the résumé overlap.",
    "Programme on the résumé differs from the record.",
    "Résumé version is older than the last approved one.",
    "Role preference section is blank.",
)
REJECT_REASONS = {
    Stage.VERIFIED: "Not shortlisted by the employer.",
    Stage.SHORTLISTED: "Did not clear the written round.",
    Stage.INTERVIEW: "Not selected after interview.",
}


@dataclass
class EventSpec:
    event_type: EventType
    from_stage: Stage | None
    to_stage: Stage
    review_state: ReviewState
    at: datetime
    actor: str | None = None
    reason: str | None = None
    turnaround: float | None = None


@dataclass
class ApplicationSpec:
    student: str
    drive: str
    channel: Channel
    submitted_at: datetime
    stage: Stage = Stage.SUBMITTED
    review_state: ReviewState = ReviewState.PENDING
    queue_entered_at: datetime | None = None
    reviewer: str | None = None
    note: str | None = None
    events: list[EventSpec] = field(default_factory=list)

    def move(
        self,
        kind: EventType,
        to: Stage,
        review: ReviewState,
        at: datetime,
        actor: str | None = None,
        reason: str | None = None,
    ) -> None:
        decided = kind in (EventType.VERIFIED, EventType.RETURNED)
        turnaround = None
        if decided and self.queue_entered_at:
            turnaround = round(business_hours_between(self.queue_entered_at, at), 4)
            self.reviewer, self.note = actor, reason
        self.events.append(
            EventSpec(
                kind,
                None if kind is EventType.SUBMITTED else self.stage,
                to,
                review,
                at,
                actor,
                reason,
                turnaround,
            )
        )
        self.stage, self.review_state = to, review
        self.queue_entered_at = at if review is ReviewState.PENDING else None


@dataclass
class DriveSpec:
    code: str
    employer: str
    role: str
    drive_date: date
    deadline: datetime


@dataclass
class Dataset:
    students: list[tuple[str, str, int]]
    drives: list[DriveSpec]
    applications: list[ApplicationSpec]


def _office(rng: random.Random, value: datetime) -> datetime:
    """Move an instant into 09:00 to 18:00 on a business day, never earlier than it was."""
    local = value.astimezone(IST)
    if local.hour >= 18:
        local = datetime.combine(local.date() + timedelta(days=1), time(9), tzinfo=IST)
        local += timedelta(minutes=rng.randint(0, 150))
    elif local.hour < 9:
        local = datetime.combine(local.date(), time(9), tzinfo=IST)
        local += timedelta(minutes=rng.randint(0, 150))
    while not is_business_day(local.date()):
        local += timedelta(days=1)
    return local.replace(second=0, microsecond=0)


def _submission(rng: random.Random, opens: date, closes: datetime) -> datetime:
    days = (closes.date() - opens).days
    while True:
        # Submissions pick up as the deadline nears.
        day = opens + timedelta(days=int(days * rng.betavariate(2.2, 1.5)))
        if day.weekday() >= 5 and rng.random() < 0.6:
            continue
        at = datetime.combine(day, time(rng.randint(8, 22), rng.randint(0, 59)), tzinfo=IST)
        if at < closes:
            return at


def _review_hours(rng: random.Random, submitted: datetime) -> float:
    """Slow while the September rush builds a backlog, faster once it settles."""
    month = submitted.month
    centre = {8: 21.0, 9: 34.0, 10: 25.0}.get(month, 20.0)
    return min(rng.lognormvariate(0, 0.55) * centre, 150.0)


def _simulate(rng: random.Random, app: ApplicationSpec, drive: DriveSpec) -> None:
    """Play one application forward, stopping at AS_OF."""
    app.move(EventType.SUBMITTED, Stage.SUBMITTED, ReviewState.PENDING, app.submitted_at)
    drive_day = datetime.combine(drive.drive_date, time(10), tzinfo=IST)
    shortlist_at = _office(rng, drive.deadline + timedelta(hours=rng.uniform(30, 40)))

    def withdraw(at: datetime, reason: str) -> None:
        review = ReviewState.CLOSED if app.stage is Stage.SUBMITTED else ReviewState.VERIFIED
        app.move(EventType.STAGE_CHANGED, Stage.WITHDRAWN, review, at, COORDINATOR, reason)

    def review(entered: datetime) -> datetime | None:
        hours = _review_hours(rng, entered)
        if drive.drive_date >= AS_OF.date() and rng.random() < 0.05:
            hours = 400.0  # nobody has picked it up: the source of today's overdue reviews
        decided = _office(rng, add_business_time(entered, timedelta(hours=hours)))
        if drive.drive_date < AS_OF.date():
            # Everything was reviewed before the shortlist on drives that already took place.
            decided = min(decided, max(entered + timedelta(minutes=30), shortlist_at))
        return decided if decided <= AS_OF else None

    decided = review(app.submitted_at)
    if decided is None:
        return
    reviewer = rng.choice(REVIEWERS)
    if rng.random() < 0.11:
        app.move(
            EventType.RETURNED,
            Stage.SUBMITTED,
            ReviewState.NEEDS_CORRECTION,
            decided,
            reviewer,
            rng.choice(RETURN_REASONS),
        )
        fixed = _office(rng, decided + timedelta(hours=rng.uniform(6, 60)))
        abandoned = rng.random() < 0.18 or fixed >= shortlist_at
        if abandoned or fixed > AS_OF:
            if shortlist_at <= AS_OF and shortlist_at > decided:
                withdraw(shortlist_at, "Correction was not completed before the shortlist.")
            return
        app.move(
            EventType.RESUBMITTED,
            Stage.SUBMITTED,
            ReviewState.PENDING,
            fixed,
            COORDINATOR,
            "Student supplied a corrected résumé.",
        )
        decided = review(fixed)
        if decided is None:
            return
    app.move(EventType.VERIFIED, Stage.VERIFIED, ReviewState.VERIFIED, decided, reviewer)

    if rng.random() < 0.03 and decided + timedelta(hours=5) < min(shortlist_at, AS_OF):
        withdraw(decided + timedelta(hours=5), "Student withdrew the application.")
        return

    def advance(at: datetime, chance: float, stage: Stage) -> bool:
        if at > AS_OF:
            return False
        if rng.random() < chance:
            app.move(EventType.STAGE_CHANGED, stage, ReviewState.VERIFIED, at, COORDINATOR)
            return True
        app.move(
            EventType.STAGE_CHANGED,
            Stage.REJECTED,
            ReviewState.VERIFIED,
            at,
            COORDINATOR,
            REJECT_REASONS[app.stage],
        )
        return False

    minute = timedelta(minutes=1)
    if not advance(max(shortlist_at, decided + minute), 0.46, Stage.SHORTLISTED):
        return
    interview_at = drive_day + timedelta(minutes=rng.randint(0, 420))
    if not advance(max(interview_at, app.events[-1].at + minute), 0.62, Stage.INTERVIEW):
        return
    offer_at = _office(rng, interview_at + timedelta(hours=rng.uniform(20, 72)))
    if not advance(offer_at, 0.36, Stage.OFFERED):
        return
    declined_at = _office(rng, offer_at + timedelta(days=rng.uniform(1, 6)))
    if rng.random() < 0.09 and declined_at <= AS_OF:
        withdraw(declined_at, "Student declined the offer.")


def build(seed: int = SEED) -> Dataset:
    rng = random.Random(seed)
    students = [
        (f"SYN26-{n:04d}", rng.choice(PROGRAMMES), rng.choice((2026, 2027, 2027, 2027)))
        for n in range(1, 521)
    ]
    drives = [
        DriveSpec(
            code=f"DRV-{index:03d}",
            employer=EMPLOYERS[(index - 1) % len(EMPLOYERS)][0],
            role=role,
            drive_date=day,
            deadline=datetime.combine(day - timedelta(days=4), time(18), tzinfo=IST),
        )
        for index, (day, _, role) in enumerate(DRIVES, start=1)
    ]
    applications: list[ApplicationSpec] = []
    for drive, (_, applicants, _) in zip(drives, DRIVES, strict=True):
        opens = max(drive.deadline.date() - timedelta(days=16), SEMESTER[0])
        for code, _, _ in rng.sample(students, applicants):
            submitted = _submission(rng, opens, min(drive.deadline, AS_OF))
            channel = rng.choices(tuple(Channel), weights=(8, 3, 1))[0]
            app = ApplicationSpec(code, drive.code, channel, submitted)
            _simulate(rng, app, drive)
            applications.append(app)
    applications.sort(key=lambda a: (a.submitted_at, a.student, a.drive))
    return Dataset(students, drives, applications)


# --- sample CSV files --------------------------------------------------------


def build_samples(data: Dataset) -> dict[str, str]:
    """Fixtures that line up with the dataset: IDs exist, and "new" pairs really are new."""
    rng = random.Random(SEED + 1)
    taken = {(a.student, a.drive) for a in data.applications}
    open_drives = [d.code for d in data.drives if d.deadline > AS_OF and d.code != "DRV-031"]
    channels = [c.value for c in Channel]

    def fresh(count: int) -> list[list[str]]:
        rows = []
        while len(rows) < count:
            pair = (rng.choice(data.students)[0], rng.choice(open_drives))
            if pair in taken:
                continue
            taken.add(pair)
            day = AS_OF.date() - timedelta(days=rng.choice((1, 2, 5, 6)))
            at = f"{day} {rng.randint(9, 20):02d}:{rng.randint(0, 59):02d}"
            rows.append([*pair, at, rng.choice(channels), ""])
        return rows

    def render(rows: list[list[str]]) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows)
        return buffer.getvalue()

    clean = fresh(40)
    clean[3][4] = "Updated résumé supplied by the department."
    extra = fresh(20)
    good = fresh(12)
    seeded = next(a for a in data.applications if a.drive == open_drives[0])
    stamp = "2026-11-16 10:15"
    messy = [
        *good[:4],
        ["", "DRV-026", stamp, "portal", ""],
        ["SYN26-0042", "", stamp, "portal", ""],
        ["SYN26-0077", "DRV-999", stamp, "portal", ""],
        ["SYN26-0101", "DRV-404", stamp, "department", ""],
        *good[4:7],
        ["SYN26-9001", "DRV-027", stamp, "portal", ""],
        ["SYN26-0123", "DRV-028", "16/11/2026", "portal", ""],
        ["SYN26-0124", "DRV-028", "2026-12-25 10:00", "portal", ""],
        ["SYN26-0125", "DRV-028", stamp, "walk-in", ""],
        ["SYN26-0126", "DRV-005", stamp, "portal", ""],
        ["SYN26-0127", "DRV-028", stamp],
        ["SYN26-0128", "DRV-028", stamp, "portal", "", "unexpected extra cell"],
        good[0],
        [seeded.student, seeded.drive, stamp, "portal", ""],
        ["", "", "yesterday", "portal", ""],
        *good[7:],
    ]
    return {
        "template.csv": render([["SYN26-0001", "DRV-026", stamp, "portal", "Optional note"]]),
        "clean_applications.csv": render(clean),
        "overlap_applications.csv": render(clean[:20] + extra),
        "messy_applications.csv": render(messy),
    }


# --- loading -----------------------------------------------------------------


def _insert_new(db: Session, table, rows: list[dict], returning=None) -> list:
    if not rows:
        return []
    statement = insert(table).on_conflict_do_nothing()
    if returning is None:
        db.execute(statement, rows)
        return []
    found = []
    for start in range(0, len(rows), 500):
        result = db.execute(statement.values(rows[start : start + 500]).returning(*returning))
        found.extend(result)
    return found


def load(db: Session) -> dict[str, int]:
    """Insert whatever is missing. Returns how many rows were added."""
    db.execute(text("SELECT pg_advisory_xact_lock(727402)"))
    data = build()
    _insert_new(
        db,
        DatasetMeta,
        [
            {
                "id": 1,
                "label": LABEL,
                "seed": SEED,
                "reference_time": AS_OF,
                "semester_start": SEMESTER[0],
                "semester_end": SEMESTER[1],
            }
        ],
    )
    staff = [
        {
            "username": name.lower().replace(" ", "."),
            "display_name": name,
            "role": Role.REVIEWER if name in REVIEWERS else Role.COORDINATOR,
        }
        for name in (*REVIEWERS, COORDINATOR)
    ]
    _insert_new(db, User, staff)
    users = dict(db.execute(select(User.display_name, User.id)).all())

    added_students = _insert_new(
        db,
        Student,
        [{"code": c, "programme": p, "graduation_year": y} for c, p, y in data.students],
        [Student.id],
    )
    _insert_new(db, Employer, [{"name": n, "sector": s} for n, s in EMPLOYERS])
    employers = dict(db.execute(select(Employer.name, Employer.id)).all())
    added_drives = _insert_new(
        db,
        Drive,
        [
            {
                "code": d.code,
                "employer_id": employers[d.employer],
                "role_title": d.role,
                "drive_date": d.drive_date,
                "application_deadline": d.deadline,
            }
            for d in data.drives
        ],
        [Drive.id],
    )
    students = dict(db.execute(select(Student.code, Student.id)).all())
    drives = dict(db.execute(select(Drive.code, Drive.id)).all())

    specs = {(students[a.student], drives[a.drive]): a for a in data.applications}
    inserted = _insert_new(
        db,
        Application,
        [
            {
                "student_id": student_id,
                "drive_id": drive_id,
                "stage": a.stage,
                "review_state": a.review_state,
                "channel": a.channel,
                "submitted_at": a.submitted_at,
                "queue_entered_at": a.queue_entered_at,
                "review_due_at": review_due_at(a.queue_entered_at) if a.queue_entered_at else None,
                "review_note": a.note,
                "reviewer_id": users[a.reviewer] if a.reviewer else None,
                "version": len(a.events),
            }
            for (student_id, drive_id), a in specs.items()
        ],
        [Application.student_id, Application.drive_id, Application.id],
    )
    events = [
        {
            "application_id": app_id,
            "event_type": e.event_type,
            "from_stage": e.from_stage,
            "to_stage": e.to_stage,
            "review_state": e.review_state,
            "reason": e.reason,
            "actor_id": users[e.actor] if e.actor else None,
            "occurred_at": e.at,
            "turnaround_hours": e.turnaround,
        }
        for student_id, drive_id, app_id in inserted
        for e in specs[(student_id, drive_id)].events
    ]
    _insert_new(db, ApplicationEvent, events)
    db.commit()
    return {
        "students": len(added_students),
        "drives": len(added_drives),
        "applications": len(inserted),
        "events": len(events),
    }
