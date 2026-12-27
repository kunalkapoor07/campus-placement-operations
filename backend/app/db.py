from collections.abc import Iterator
from functools import lru_cache

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session

from app.config import get_settings

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@lru_cache
def get_engine() -> Engine:
    return create_engine(
        get_settings().database_url.get_secret_value(),
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=5,
        pool_recycle=280,
    )


def get_db(request: Request) -> Iterator[Session]:
    """One session per request.

    Safe HTTP methods run in a READ ONLY transaction, so PostgreSQL itself rejects a write
    if a read endpoint ever attempts one.
    """
    engine = get_engine()
    if request.method in SAFE_METHODS:
        engine = engine.execution_options(postgresql_readonly=True)
    with Session(engine, expire_on_commit=False) as session:
        yield session
