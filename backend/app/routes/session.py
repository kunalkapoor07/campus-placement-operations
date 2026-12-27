from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy.orm import Session

from app.auth import COOKIE_NAME, login_throttle, optional_session, require_staff, sign_in
from app.db import get_db
from app.errors import AppError
from app.models import UserSession
from app.schemas import CurrentUser, LoginRequest, SessionInfo

router = APIRouter(prefix="/api/session", tags=["session"])


def _info(session: UserSession | None) -> SessionInfo:
    if session is None:
        return SessionInfo(user=None)
    user = session.user
    return SessionInfo(
        user=CurrentUser(
            username=user.username,
            display_name=user.display_name,
            role=user.role,
            csrf_token=session.csrf_token,
        )
    )


@router.get("")
def current_session(session: UserSession | None = Depends(optional_session)) -> SessionInfo:
    return _info(session)


@router.post("")
def login(
    body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)
) -> SessionInfo:
    client = request.client.host if request.client else "unknown"
    key = f"{client}|{body.username.strip().lower()}"
    login_throttle.check(key)
    try:
        session = sign_in(db, response, body.username, body.password)
    except AppError:
        login_throttle.fail(key)
        raise
    login_throttle.reset(key)
    return _info(session)


@router.delete("")
def logout(
    response: Response,
    session: UserSession = Depends(require_staff),
    db: Session = Depends(get_db),
) -> SessionInfo:
    db.delete(session)
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return SessionInfo(user=None)
