"""Serves the built app for Playwright from a throwaway database.

The database is wiped on every start, so its name must end in _e2e.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ["DATABASE_URL"] = os.environ.get(
    "E2E_DATABASE_URL", "postgresql://placement:placement@localhost:5432/placement_e2e"
)
os.environ["ENVIRONMENT"] = "test"
os.environ["CLOCK_MODE"] = "demo"
os.environ["STATIC_DIR"] = str(ROOT / "frontend" / "dist")
# Throwaway accounts for a throwaway database; the Playwright tests use the same values.
os.environ["STAFF_COORDINATOR_USERNAME"] = "e2e.coordinator"
os.environ["STAFF_COORDINATOR_PASSWORD"] = "e2e-only-password"
os.environ["STAFF_REVIEWER_USERNAME"] = "e2e.reviewer"
os.environ["STAFF_REVIEWER_PASSWORD"] = "e2e-only-password"


def main() -> None:
    # Imported here so the settings above are already in place.
    from sqlalchemy import text

    from app import cli
    from app.db import get_engine

    engine = get_engine()
    if not (engine.url.database or "").endswith("_e2e"):
        raise SystemExit("Refusing to wipe a database whose name does not end in _e2e.")
    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cli.start()


if __name__ == "__main__":
    main()
