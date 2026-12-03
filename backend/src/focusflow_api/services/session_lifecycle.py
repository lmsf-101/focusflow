from datetime import UTC, datetime

from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.session_enums import SessionEvent
from focusflow_api.domain.pomodoro.session_state import transition
from focusflow_api.models import PomodoroSession
from focusflow_api.services.session_intervals import get_open_interval
from focusflow_api.services.session_time_entries import get_time_entries


def abandon_session(db: Session, pomodoro_session: PomodoroSession) -> None:
    new_session_state = transition(pomodoro_session.status, SessionEvent.QUIT_SESSION)

    abandoned_at = datetime.now(UTC)

    open_pomodoro_interval = get_open_interval(db, pomodoro_session.id)

    if open_pomodoro_interval is not None:
        open_pomodoro_interval.ended_at = abandoned_at

    if pomodoro_session.session_tasks is not None:
        total_seconds_by_task = {t.id: 0.0 for t in pomodoro_session.session_tasks}

        time_entries = get_time_entries(db, pomodoro_session.id)

        for time_entry in time_entries:
            ended_at = time_entry.ended_at or abandoned_at

            time_entry_delta = ended_at - time_entry.started_at
            total_seconds_by_task[time_entry.session_task_id] += (
                time_entry_delta.total_seconds()
            )

            db.delete(time_entry)

        for task in pomodoro_session.session_tasks:
            task.actual_minutes += int(total_seconds_by_task[task.id] // 60)

    pomodoro_session.ended_at = abandoned_at
    pomodoro_session.status = new_session_state
