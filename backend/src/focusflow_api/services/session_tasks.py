from datetime import UTC, datetime

from sqlalchemy.orm import Session

from focusflow_api.models import PomodoroSessionTask
from focusflow_api.services.session_time_entries import get_open_time_entries


def set_session_task_completion(
    db: Session, session_task: PomodoroSessionTask, completed: bool
):

    if completed:
        task_time_entries = [
            t
            for t in get_open_time_entries(db, session_task.pomodoro_session_id)
            if t.session_task_id == session_task.id
        ]

        completed_at = datetime.now(UTC)

        for time_entry in task_time_entries:
            time_entry.ended_at = completed_at

    session_task.completed = completed
