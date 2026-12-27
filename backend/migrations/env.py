from alembic import context
from sqlalchemy import text

from app.db import get_engine
from app.models import Base

# The URL comes from DATABASE_URL through app.config, never from alembic.ini.


def run_migrations() -> None:
    with get_engine().connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
        with context.begin_transaction():
            # Two instances may start at once; the second waits, then finds nothing to do.
            connection.execute(text("SELECT pg_advisory_xact_lock(727401)"))
            context.run_migrations()


run_migrations()
