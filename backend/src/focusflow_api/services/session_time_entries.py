from datetime import UTC, datetime

from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from focusflow_api.domain.pomodoro.errors import PomodoroConflictError
from focusflow_api.domain.pomodoro.session_enums import IntervalType, SessionEvent
from focusflow_api.domain.pomodoro.session_state import transition
from focusflow_api.models import PomodoroSession, PomodoroSessionTask, PomodoroTimeEntry
from focusflow_api.services.session_interval_queries import get_open_interval


def _check_for_existing_time_entry(
    time_entries: list[PomodoroTimeEntry], session_task_id: int
) -> PomodoroTimeEntry | None:
    existing_entry = next(
        (entry for entry in time_entries if entry.session_task_id == session_task_id),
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


def settle_time_entries(
    db: Session, pomodoro_session: PomodoroSession, ended_at: datetime
):
    total_seconds_by_task = {t.id: 0.0 for t in pomodoro_session.session_tasks}
    time_entries = get_time_entries(db, pomodoro_session.id)
    for time_entry in time_entries:
        end_time = time_entry.ended_at or ended_at

        time_entry_delta = end_time - time_entry.started_at
        total_seconds_by_task[time_entry.session_task_id] += (
            time_entry_delta.total_seconds()
        )

        db.delete(time_entry)

    for task in pomodoro_session.session_tasks:
        task.actual_minutes += int(total_seconds_by_task[task.id] // 60)


def start_time_entry_for_task(
    db: Session, pomodoro_session: PomodoroSession, session_task: PomodoroSessionTask
) -> tuple[PomodoroTimeEntry, bool]:

    # Validar que la session esta en un estado valido para iniciar un tramo
    _ = transition(pomodoro_session.status, SessionEvent.START_TASK)

    # Buscar la ronda abierta y verificar si es una ronda tipo trabajo o no
    open_interval = get_open_interval(db=db, session_id=pomodoro_session.id)

    if open_interval is not None and open_interval.interval_type == IntervalType.BREAK:
        raise PomodoroConflictError("Time entry cannot be created during a break round")

    if session_task.completed:
        raise PomodoroConflictError(
            "Time entry cannot be created for a completed session task"
        )

    # Recuperar los tramos abiertos
    open_entries = get_open_time_entries(db, pomodoro_session.id)
    existing_entry = _check_for_existing_time_entry(open_entries, session_task.id)

    # Si se trata de la misma tarea, regresala y marcarlo como tramo existente, no nuevo
    if existing_entry is not None:
        return existing_entry, False

    time_entry_datetime = datetime.now(UTC)

    # Cerrar los demás tramos abiertos
    for entry in open_entries:
        entry.ended_at = time_entry_datetime

    new_time_entry = PomodoroTimeEntry(
        session_task_id=session_task.id,
        started_at=time_entry_datetime,
    )

    db.add(new_time_entry)
    db.flush()

    return new_time_entry, True
