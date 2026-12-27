"""The application state machine. This table is the single source of truth.

docs/workflow.md documents it, and a test fails if the two drift apart.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.business_time import business_hours_between, review_due_at
from app.errors import AppError, not_found
from app.models import Application, ApplicationEvent, EventType, ReviewState, Role, Stage, User


class Action(StrEnum):
    VERIFY = "verify"
    RETURN = "return_for_correction"
    RESUBMIT = "resubmit"
    SHORTLIST = "shortlist"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECT = "reject"
    WITHDRAW = "withdraw"


State = tuple[Stage, ReviewState]

_PENDING: State = (Stage.SUBMITTED, ReviewState.PENDING)
_CORRECTION: State = (Stage.SUBMITTED, ReviewState.NEEDS_CORRECTION)
_VERIFIED: State = (Stage.VERIFIED, ReviewState.VERIFIED)
_SHORTLISTED: State = (Stage.SHORTLISTED, ReviewState.VERIFIED)
_INTERVIEW: State = (Stage.INTERVIEW, ReviewState.VERIFIED)
_OFFERED: State = (Stage.OFFERED, ReviewState.VERIFIED)
_STAFF = frozenset({Role.COORDINATOR, Role.REVIEWER})
_COORDINATOR = frozenset({Role.COORDINATOR})
_REVIEWER = frozenset({Role.REVIEWER})


@dataclass(frozen=True)
class Transition:
    label: str
    sources: tuple[State, ...]
    to_stage: Stage
    roles: frozenset[Role]
    event_type: EventType = EventType.STAGE_CHANGED
    to_review_state: ReviewState = ReviewState.VERIFIED
    reason_required: bool = False


TRANSITIONS: dict[Action, Transition] = {
    Action.VERIFY: Transition(
        "Mark verified", (_PENDING,), Stage.VERIFIED, _REVIEWER, EventType.VERIFIED
    ),
    Action.RETURN: Transition(
        "Return for correction",
        (_PENDING,),
        Stage.SUBMITTED,
        _REVIEWER,
        EventType.RETURNED,
        ReviewState.NEEDS_CORRECTION,
        reason_required=True,
    ),
    Action.RESUBMIT: Transition(
        "Send back to queue",
        (_CORRECTION,),
        Stage.SUBMITTED,
        _STAFF,
        EventType.RESUBMITTED,
        ReviewState.PENDING,
        reason_required=True,
    ),
    Action.SHORTLIST: Transition("Shortlist", (_VERIFIED,), Stage.SHORTLISTED, _COORDINATOR),
    Action.INTERVIEW: Transition(
        "Move to interview", (_SHORTLISTED,), Stage.INTERVIEW, _COORDINATOR
    ),
    Action.OFFER: Transition("Record offer", (_INTERVIEW,), Stage.OFFERED, _COORDINATOR),
    Action.REJECT: Transition(
        "Reject",
        (_VERIFIED, _SHORTLISTED, _INTERVIEW),
        Stage.REJECTED,
        _COORDINATOR,
        reason_required=True,
    ),
    Action.WITHDRAW: Transition(
        "Withdraw",
        (_PENDING, _CORRECTION, _VERIFIED, _SHORTLISTED, _INTERVIEW, _OFFERED),
        Stage.WITHDRAWN,
        _COORDINATOR,
        reason_required=True,
    ),
}


def state_label(state: State) -> str:
    stage, review_state = state
    if review_state is ReviewState.NEEDS_CORRECTION:
        return "Needs correction"
    return stage.value.capitalize()


def available_actions(application: Application, role: Role | None) -> list[Action]:
    if role is None:
        return []
    state = (application.stage, application.review_state)
    return [a for a, t in TRANSITIONS.items() if role in t.roles and state in t.sources]


def apply_action(
    db: Session,
    *,
    application_id: int,
    action: Action,
    expected_version: int,
    reason: str | None,
    actor: User,
    now: datetime,
) -> Application:
    """Lock the row, check role, version and state, then write the change and its history.

    The caller's transaction covers both writes; commit happens here so neither can land alone.
    """
    transition = TRANSITIONS[action]
    if actor.role not in transition.roles:
        allowed = " or ".join(sorted(r.value for r in transition.roles))
        raise AppError(
            403,
            "forbidden",
            f"“{transition.label}” needs the {allowed} role.",
        )

    application = db.scalar(
        select(Application)
        .where(Application.id == application_id)
        .with_for_update(of=Application)
        .execution_options(populate_existing=True)
    )
    if application is None:
        raise not_found("Application")

    state = (application.stage, application.review_state)
    if application.version != expected_version:
        raise AppError(
            409,
            "stale_version",
            "Someone else changed this application after you opened it. "
            f"It is now “{state_label(state)}”. Check the latest history, then try again.",
            {"current_version": application.version, "current_status": state_label(state)},
        )
    if state not in transition.sources:
        options = [TRANSITIONS[a].label for a in available_actions(application, actor.role)]
        raise AppError(
            409,
            "invalid_transition",
            f"“{transition.label}” is not possible from “{state_label(state)}”. "
            + (f"Available now: {', '.join(options)}." if options else "No actions are available."),
            {"current_status": state_label(state), "available": options},
        )
    reason = (reason or "").strip() or None
    if transition.reason_required and reason is None:
        raise AppError(422, "reason_required", f"Give a reason for “{transition.label}”.")

    is_decision = action in (Action.VERIFY, Action.RETURN)
    turnaround = (
        business_hours_between(application.queue_entered_at, now)
        if is_decision and application.queue_entered_at
        else None
    )
    to_review_state = transition.to_review_state
    if action is Action.WITHDRAW and application.stage is Stage.SUBMITTED:
        to_review_state = ReviewState.CLOSED

    db.add(
        ApplicationEvent(
            application_id=application.id,
            event_type=transition.event_type,
            from_stage=application.stage,
            to_stage=transition.to_stage,
            review_state=to_review_state,
            reason=reason,
            actor_id=actor.id,
            occurred_at=now,
            turnaround_hours=turnaround,
        )
    )
    application.stage = transition.to_stage
    application.review_state = to_review_state
    in_queue = to_review_state is ReviewState.PENDING
    application.queue_entered_at = now if in_queue else None
    application.review_due_at = review_due_at(now) if in_queue else None
    if is_decision:
        application.reviewer_id = actor.id
        application.review_note = reason
    application.version += 1
    db.commit()
    db.expire_all()
    return application
