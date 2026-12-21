from sqlalchemy.orm.session import Session
from sqlalchemy.sql import select

from focusflow_api.domain.pomodoro.session_enums import IntervalType
from focusflow_api.models import PomodoroInterval


def get_interval(
    db: Session, session_id: int, interval_id: int
) -> PomodoroInterval | None:

    stmnt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == session_id,
        PomodoroInterval.id == interval_id,
    )

    return db.scalar(stmnt)


def get_work_intervals(db: Session, session_id: int) -> list[PomodoroInterval]:
    stmnt = (
        select(PomodoroInterval)
        .where(
            PomodoroInterval.pomodoro_session_id == session_id,
            PomodoroInterval.interval_type == IntervalType.WORK,
        )
        .order_by(PomodoroInterval.position.asc())
    )

    return db.scalars(stmnt).all()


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
