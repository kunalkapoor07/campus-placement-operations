# Deployment

The app is one Docker image plus a PostgreSQL database. The chosen host is Vercel, which builds the
root `Dockerfile` with its container runtime (in beta when checked on 27 December 2026). The database
is Prisma Postgres on its free plan, created from the Vercel dashboard. The free plan allows 100,000
database operations a month across all of the account's Prisma databases.

## Settings

Set these in the Vercel project, for Production only.

| Name | Value |
| --- | --- |
| `ENVIRONMENT` | `production` (turns on secure cookies) |
| `PORT` | `8000` |
| `DATABASE_URL` | Added by Vercel when you connect the database, marked as sensitive |

Do not set any `STAFF_*` variable on a public demo. Without them no one can sign in, so the site is
read-only. `vercel.json` selects the container framework and the Singapore region. Create the database
in Singapore too, or change `regions` to match. Turn on **Automatically expose System Environment
Variables**, so `/healthz` can report the commit.

Keep the production database separate from the test databases, and do not give preview deployments the
production `DATABASE_URL`.

## First deployment

1. Import the GitHub repository in Vercel and add the settings above.
2. In the project's **Storage** tab, create a Prisma Postgres database in Singapore and connect it to
   Production only. Any PostgreSQL works if you set `DATABASE_URL` yourself.
3. Push to `main`, or redeploy the latest commit. After that, every push to `main` deploys.

## What happens on start

The container runs `python -m app.cli start`, which:

1. applies any missing Alembic migrations,
2. adds missing synthetic records and leaves existing ones alone,
3. creates staff accounts only if `STAFF_*` variables are set,
4. starts the server on `$PORT`.

If a migration fails, the server does not start. To run a step by hand, set `DATABASE_URL` in your
shell and run `uv run python -m app.cli migrate` or `seed` from `backend/`.

## Health checks

- `/healthz`: the process is up. It also returns the deployed commit SHA.
- `/readyz`: the database answers, with the migration it is on.

## Check a deployment

```bash
curl https://YOUR-URL/healthz      # commit matches the one you deployed
curl https://YOUR-URL/readyz       # "status":"ready"
curl -i -X POST https://YOUR-URL/api/applications/1/actions \
  -H 'content-type: application/json' -d '{"action":"verify","expected_version":1}'   # 401
```

The last call must return `401 sign_in_required`. Run signed-in write tests against a local database
only.

## Rollback

- **App:** use Instant Rollback in Vercel. The Hobby plan only goes back to the previous production
  deployment. For an older one, revert the commit and push.
- **Database:** a rollback of the app does not undo migrations. Keep migrations backward compatible,
  so the previous version still runs. `uv run alembic downgrade -1` reverses the latest one, but
  downgrading the first migration drops every table.
- **Demo data:** all records can be generated again. The simplest reset is an empty database and a
  restart.
