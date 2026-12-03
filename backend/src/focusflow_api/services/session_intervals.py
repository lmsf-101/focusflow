from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from focusflow_api.models import PomodoroInterval


def get_open_interval(db: Session, session_id: int) -> PomodoroInterval | None:

    stmnt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == session_id,
        PomodoroInterval.started_at.is_not(None),
        PomodoroInterval.ended_at.is_(None),
    )

    return db.scalar(stmnt)
