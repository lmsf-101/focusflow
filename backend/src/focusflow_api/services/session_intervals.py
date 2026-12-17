from datetime import UTC, datetime

from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from focusflow_api.domain.pomodoro.errors import PomodoroConflictError
from focusflow_api.domain.pomodoro.interval_order import next_interval_key
from focusflow_api.domain.pomodoro.session_enums import IntervalType, SessionEvent
from focusflow_api.domain.pomodoro.session_state import transition
from focusflow_api.models import PomodoroInterval, PomodoroSession
from focusflow_api.services.session_time_entries import (
    get_open_time_entries,
    settle_time_entries,
)


def get_interval(
    db: Session, session_id: int, interval_id: int
) -> PomodoroInterval | None:

    stmnt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == session_id,
        PomodoroInterval.id == interval_id,
    )

    return db.scalar(stmnt)


def get_open_interval(db: Session, session_id: int) -> PomodoroInterval | None:

    stmnt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == session_id,
        PomodoroInterval.started_at.is_not(None),
        PomodoroInterval.ended_at.is_(None),
    )

    return db.scalar(stmnt)


def get_interval_by_key(
    db: Session, session_id: int, interval_type: IntervalType, position: int
) -> PomodoroInterval | None:

    stmnt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == session_id,
        PomodoroInterval.interval_type == interval_type,
        PomodoroInterval.position == position,
    )

    return db.scalar(stmnt)


def finish_interval(
    db: Session, pomodoro_session: PomodoroSession, interval: PomodoroInterval
) -> tuple[PomodoroInterval, PomodoroInterval | None]:

    _ = transition(pomodoro_session.status, SessionEvent.REGISTER_INTERVAL)

    # Una ronda que aún no empezó no se puede terminar. Se lanza un PomodoroConflictError (409)
    if interval.started_at is None:
        raise PomodoroConflictError(
            "The interval has not started yet; finish the previous interval first"
        )

    # La sucesora se busca antes de modificar:
    next_interval_type, next_interval_position = next_interval_key(
        interval.interval_type, interval.position
    )

    next_interval = get_interval_by_key(
        db=db,
        session_id=pomodoro_session.id,
        interval_type=next_interval_type,
        position=next_interval_position,
    )

    # Si la ronda ya estaba cerrada, regresar junto con la sucesora sin modificar nada (200)
    if interval.ended_at is not None:
        return (interval, next_interval)

    finish_datetime = datetime.now(UTC)
    interval.ended_at = finish_datetime

    if interval.interval_type == IntervalType.WORK:
        for time_entry in get_open_time_entries(db, pomodoro_session.id):
            time_entry.ended_at = finish_datetime

    if next_interval is None:
        settle_time_entries(
            db=db, pomodoro_session=pomodoro_session, ended_at=finish_datetime
        )

        pomodoro_session.status = transition(
            pomodoro_session.status, SessionEvent.COMPLETE_SESSION
        )

        pomodoro_session.ended_at = finish_datetime
        return (interval, None)

    next_interval.started_at = finish_datetime

    return (interval, next_interval)
