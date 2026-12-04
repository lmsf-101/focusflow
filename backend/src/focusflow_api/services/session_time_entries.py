from datetime import UTC, datetime

from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from focusflow_api.models import PomodoroSessionTask, PomodoroTimeEntry


def _check_for_existing_time_entry(db, session_id, session_task_id):
    open_time_entries = get_open_time_entries(db, session_id)

    existing_entry = next(
        (
            entry
            for entry in open_time_entries
            if entry.session_task_id == session_task_id
        ),
        None,
    )

    return existing_entry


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


def start_time_entry_for_task(
    db: Session, session_id: int, session_task_id: int
) -> tuple[PomodoroTimeEntry, bool]:

    existing_entry = _check_for_existing_time_entry(db, session_id, session_task_id)

    if existing_entry is not None:
        return existing_entry, False

    new_time_entry = PomodoroTimeEntry(
        session_task_id=session_task_id,
        started_at=datetime.now(UTC),
    )

    db.add(new_time_entry)
    db.flush()

    return new_time_entry, True
