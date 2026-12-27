from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import DatasetMeta


def current_time(db: Session) -> datetime:
    """The application's "now".

    In demo mode this is the seeded reference time, so overdue and upcoming records stay
    meaningful however long the demo is online.
    """
    if get_settings().clock_mode == "demo":
        reference = db.scalar(select(DatasetMeta.reference_time))
        if reference is not None:
            return reference
    return datetime.now(UTC)
