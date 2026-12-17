from datetime import UTC, datetime

from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.session_enums import SessionEvent
from focusflow_api.domain.pomodoro.session_state import transition
from focusflow_api.models import PomodoroSession
from focusflow_api.services.session_interval_queries import get_open_interval
from focusflow_api.services.session_time_entries import (
    settle_time_entries,
)


def abandon_session(db: Session, pomodoro_session: PomodoroSession) -> None:
    new_session_state = transition(pomodoro_session.status, SessionEvent.QUIT_SESSION)

    abandoned_at = datetime.now(UTC)

    open_pomodoro_interval = get_open_interval(db, pomodoro_session.id)

    if open_pomodoro_interval is not None:
        open_pomodoro_interval.ended_at = abandoned_at

    if pomodoro_session.session_tasks is not None:
        settle_time_entries(db, pomodoro_session, abandoned_at)

    pomodoro_session.ended_at = abandoned_at
    pomodoro_session.status = new_session_state
