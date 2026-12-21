from datetime import UTC, datetime

from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.session_enums import SessionEvent, SessionStatus
from focusflow_api.domain.pomodoro.session_state import transition
from focusflow_api.models import PomodoroSession
from focusflow_api.services.session_interval_queries import get_open_interval
from focusflow_api.services.session_summary import build_session_summary
from focusflow_api.services.session_time_entries import (
    settle_time_entries,
)


def close_session(
    db: Session,
    pomodoro_session: PomodoroSession,
    new_session_status: SessionStatus,
    ended_at: datetime,
):

    settle_time_entries(db, pomodoro_session, ended_at)

    pomodoro_session.summary = build_session_summary(db, pomodoro_session)

    pomodoro_session.ended_at = ended_at
    pomodoro_session.status = new_session_status


def abandon_session(db: Session, pomodoro_session: PomodoroSession) -> None:
    new_session_status = transition(pomodoro_session.status, SessionEvent.QUIT_SESSION)
    abandoned_at = datetime.now(UTC)

    open_pomodoro_interval = get_open_interval(db, pomodoro_session.id)

    if open_pomodoro_interval is not None:
        open_pomodoro_interval.ended_at = abandoned_at

    close_session(db, pomodoro_session, new_session_status, abandoned_at)
