# Campus Placement Operations

A dashboard for the work behind campus placements: checking applications, tracking drives, importing
spreadsheets and reporting on the result.

> **Independent portfolio project by Kunal Kapoor, using entirely synthetic data.** Every student,
> employer, drive and application is fictional. It is not affiliated with, or endorsed by, any
> institute.

**Live demo:** <https://campus-placement-operations.vercel.app>. It is read-only and needs no account.

![Overview page with four KPIs, the review queue and upcoming deadlines](docs/screenshots/overview-desktop.png)

## The problem

Placement offices often run on spreadsheets. Rows arrive twice, IDs are mistyped, nobody can tell
which reviews are late, and two people can overwrite the same record. This project puts those four
problems in one workflow: **import, verify, track, report**.

## What it does

| Page | What to try |
| --- | --- |
| Overview | Four KPIs that link to their matching records, the review queue, deadlines, funnel and turnaround. **Explore the demo** is a short guided route. |
| Verification | Search, filter and sort the queue. Open a record for its history. Reviewers verify it or return it with a reason. |
| Drives | Every drive with its next milestone, and its applications by stage. |
| Imports | Preview the messy sample: 26 rows, of which 12 are valid, 2 duplicate and 12 invalid, each with what to fix. |
| Reports | Funnel, review turnaround, backlog age and offers, each with a CSV export that adds up to the same totals. |

Visitors need no account and cannot change anything. Coordinators import files and move stages.
Reviewers verify or return records. The server enforces both roles.

<p>
  <img src="docs/screenshots/verification-mobile.png" width="260" alt="Verification queue on a phone">
  <img src="docs/screenshots/import-preview-desktop.png" width="560" alt="Import preview listing each problem row">
</p>

## Run it locally

You need Docker.

```bash
docker compose up --build
```

Open <http://localhost:8000>. The first start migrates the database and adds the synthetic data.

To sign in as staff, copy `.env.example` to `.env`, set the two passwords (12 characters or more),
and run the command again. `docker compose down -v` deletes the local database.

To add missing demo records again at any time, without overwriting anything:

```bash
docker compose exec app python -m app.cli seed
```

### Develop without Docker

You need Python 3.13, [uv](https://docs.astral.sh/uv/), Node 22 and PostgreSQL 16 with a database,
user and password all named `placement`.

```bash
cd backend && uv sync && uv run python -m app.cli migrate && uv run python -m app.cli seed
uv run uvicorn app.main:app --reload          # API on :8000
cd frontend && npm ci && npm run dev          # in a second terminal
```

## Architecture

```mermaid
flowchart LR
    V[Visitor, read-only] --> S
    C[Coordinator or reviewer] -->|session cookie + CSRF token| S
    subgraph Image[One Docker image]
        S[FastAPI] -->|serves| W[React bundle]
        S --> R[Role check, then state machine]
    end
    S -->|every GET: READ ONLY transaction| P[(PostgreSQL)]
    R -->|row lock, version check, history| P
```

React, TypeScript, Vite and Tailwind on the front. FastAPI, SQLAlchemy and Alembic on PostgreSQL at
the back. TypeScript types are generated from the API description, and CI fails if they drift.

Decisions worth discussing:

- **State changes go through one table.** [docs/workflow.md](docs/workflow.md) lists every allowed
  move, and a test compares that page with the code.
- **Two reviewers cannot overwrite each other.** Each change locks the row and checks its version.
  The slower person gets a `409` that says what happened.
- **Imports are safe to repeat.** An idempotency key, a duplicate check and a unique database
  constraint each stop a different way of saving a row twice.
- **Read-only is enforced twice.** Write routes need a session, and every GET runs in a PostgreSQL
  read-only transaction.
- **The demo date is fixed** at 18 November 2026, so "overdue" and "upcoming" always mean something.
  `CLOCK_MODE=live` uses the real time.

## Sample CSV files

They are in [`backend/app/samples`](backend/app/samples) and on the Imports page: a template, a
clean file, an overlapping file and a messy one. The header must be exactly
`student_id,drive_id,submitted_at,channel,review_note`. Limits are 512 KB and 2,000 rows. The
uploaded file is not kept.

## Tests

The tests need PostgreSQL databases named `placement_test` and `placement_e2e`, owned by the same
`placement` user. They refuse to touch any other database.

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run pytest

cd frontend
npm run lint && npm run typecheck && npm run build
npx playwright install chromium && npm run e2e     # needs the build
```

There are 92 backend tests and 34 browser tests, which cover 390, 768 and 1440 px and include
automated accessibility checks. [CI](.github/workflows/ci.yml) runs all of them against throwaway
databases, then builds and starts the production image. It uses no secrets.

## Metric definitions

The short version is below. [docs/metrics.md](docs/metrics.md) has the full rules.

| Metric | Meaning |
| --- | --- |
| Pending verification | Applications in the review queue now. Records returned for correction are not counted. |
| Overdue review | In the queue for more than 48 business hours (two business days, Monday to Friday, India time). |
| Funnel | Applications *submitted* in the period, and how many reached each stage by the cutoff. |
| Turnaround | Median business hours from queue entry to a verify or return decision *made* in the period. |
| Offers issued | Offers *made* in the period, whenever the application was submitted. |

## More documentation

- [Synthetic dataset](docs/dataset.md)
- [Workflow and transition table](docs/workflow.md)
- [Metrics](docs/metrics.md) and [Power BI guide](docs/power-bi.md)
- [Deployment, migration, seeding and rollback](docs/deployment.md)

## Limitations

- Public holidays count as business days. Only weekends are excluded.
- There is no user management, password reset or single sign-on. Staff accounts come from environment
  variables.
- Sign-in throttling is kept in memory, so each running instance counts separately.
- The live demo runs on free plans. The first visit after a quiet spell is slower, because the server
  has to start again.
- Résumés are not stored. A review covers the record, not a document.
- The synthetic data is not modelled on any real placement season, so its rates say nothing about one.
