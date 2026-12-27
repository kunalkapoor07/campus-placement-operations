"""Operational commands: python -m app.cli {migrate,seed,staff,samples,openapi,start}"""

import argparse
import json
import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app import seed
from app.auth import hash_password
from app.config import get_settings
from app.db import get_engine
from app.models import Role, User

BACKEND = Path(__file__).resolve().parent.parent


def migrate() -> None:
    command.upgrade(Config(BACKEND / "alembic.ini"), "head")
    print("Database is at the latest migration.")


def load_seed() -> None:
    with Session(get_engine()) as db:
        added = seed.load(db)
    if any(added.values()):
        print("Added synthetic records:", ", ".join(f"{n} {k}" for k, n in added.items()))
    else:
        print("Synthetic dataset already present; nothing changed.")


def create_staff() -> None:
    """Create or update the accounts named in STAFF_* variables. Does nothing without them."""
    settings = get_settings()
    accounts = [
        (
            Role.COORDINATOR,
            settings.staff_coordinator_username,
            settings.staff_coordinator_password,
        ),
        (Role.REVIEWER, settings.staff_reviewer_username, settings.staff_reviewer_password),
    ]
    created = 0
    with Session(get_engine()) as db:
        for role, username, password in accounts:
            if not username or not password:
                continue
            if len(password.get_secret_value()) < 12:
                sys.exit(f"The {role.value} password must have at least 12 characters.")
            values = {
                "username": username.strip().lower(),
                "display_name": f"{role.value.capitalize()} (local)",
                "role": role,
                "password_hash": hash_password(password.get_secret_value()),
            }
            statement = insert(User).values(values)
            db.execute(
                statement.on_conflict_do_update(
                    index_elements=[User.username],
                    set_={"role": role, "password_hash": values["password_hash"]},
                )
            )
            created += 1
        db.commit()
    print(f"Staff accounts ready: {created}.")


def write_samples() -> None:
    target = Path(__file__).parent / "samples"
    for name, content in seed.build_samples(seed.build()).items():
        (target / name).write_text(content, encoding="utf-8")
        print(f"Wrote {name}")


def write_openapi() -> None:
    """Refresh docs/openapi.json, the source of the frontend's types."""
    from app.main import app

    target = BACKEND.parent / "docs" / "openapi.json"
    target.write_text(json.dumps(app.openapi(), indent=2) + "\n", encoding="utf-8")
    print("Wrote docs/openapi.json")


def start() -> None:
    """Container entry point: prepare the database, then hand over to uvicorn."""
    migrate()
    load_seed()
    create_staff()
    sys.stdout.flush()
    port = os.environ.get("PORT", "8000")
    args = ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", port]  # noqa: S104
    os.execvp("uvicorn", args)  # noqa: S606, S607


COMMANDS = {
    "migrate": migrate,
    "seed": load_seed,
    "staff": create_staff,
    "samples": write_samples,
    "openapi": write_openapi,
    "start": start,
}

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=COMMANDS)
    COMMANDS[parser.parse_args().command]()
