from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from focusflow_api.models import PomodoroSessionTask, PomodoroTimeEntry


def get_open_time_entries(db: Session, session_id: int) -> list[PomodoroTimeEntry]:

    stmnt = (
        select(PomodoroTimeEntry)
        .join(
            PomodoroSessionTask,
            PomodoroTimeEntry.session_task_id == PomodoroSessionTask.id,
        )
        .where(
            PomodoroSessionTask.pomodoro_session_id == session_id,
            PomodoroTimeEntry.ended_at.is_(None),
        )
    )

    return list(db.scalars(stmnt).all())


def get_time_entries(db: Session, session_id: int) -> list[PomodoroTimeEntry]:

    stmnt = (
        select(PomodoroTimeEntry)
        .join(
            PomodoroSessionTask,
            PomodoroTimeEntry.session_task_id == PomodoroSessionTask.id,
        )
        .where(
            PomodoroSessionTask.pomodoro_session_id == session_id,
        )
    )

    return list(db.scalars(stmnt).all())
