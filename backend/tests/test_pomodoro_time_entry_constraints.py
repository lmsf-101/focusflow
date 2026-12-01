from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.session_enums import SessionStatus
from focusflow_api.models import (
    PomodoroMode,
    PomodoroSession,
    PomodoroSessionTask,
    PomodoroTimeEntry,
    Task,
    TaskPriority,
    TaskStatus,
    User,
)
from focusflow_api.security import hash_password


@pytest.fixture(scope="function")
def get_user_id(db_session: Session):
    test_user = User(
        email="user_test@test.com", hashed_password=hash_password("test-123")
    )

    db_session.add(test_user)
    db_session.flush()

    return test_user.id


@pytest.fixture(scope="function")
def get_session_task_id(db_session: Session, get_user_id):
    USER_CONFIG = {
        "schema_version": 1,
        "params": {
            "mode": "classic",
            "start_minutes": 25,
            "break_minutes": 5,
            "num_of_rounds": 3,
        },
        "plan": {"work_times": [25, 25, 25], "break_times": [5, 5]},
    }

    test_pomodoro_session = PomodoroSession(
        owner_id=get_user_id,
        mode=PomodoroMode.CLASSIC,
        status=SessionStatus.ACTIVE,
        planned_config=USER_CONFIG,
    )

    db_session.add(test_pomodoro_session)

    test_task = Task(
        title="Test Title",
        owner_id=get_user_id,
        priority=TaskPriority.MEDIUM,
        status=TaskStatus.PENDING,
    )

    db_session.add(test_task)
    db_session.flush()

    test_session_task = PomodoroSessionTask(
        pomodoro_session_id=test_pomodoro_session.id,
        task_id=test_task.id,
        task_title=test_task.title,
    )

    db_session.add(test_session_task)
    db_session.flush()

    return test_session_task.id


# Prueba válida de Pomodoro Time Entry
@pytest.mark.integration
def test_pomodoro_time_entry_for_session_task(db_session, get_session_task_id):

    pomodoro_time_entry = PomodoroTimeEntry(
        session_task_id=get_session_task_id, started_at=datetime.now(UTC)
    )

    db_session.add(pomodoro_time_entry)

    db_session.flush()

    assert pomodoro_time_entry.id is not None


# Validar que PomodoroTimeEntry falla si ended_at es una fecha previa que started_at
@pytest.mark.integration
def test_pomodoro_time_entry_fails_if_it_ended_sooner_than_started_at(
    db_session, get_session_task_id
):

    pomodoro_time_entry = PomodoroTimeEntry(
        session_task_id=get_session_task_id,
        started_at=datetime.now(UTC) + timedelta(minutes=20),
        ended_at=datetime.now(UTC),
    )

    with pytest.raises(IntegrityError) as exc_info:
        db_session.add(pomodoro_time_entry)
        db_session.flush()

    assert (
        exc_info.value.orig.diag.constraint_name
        == "ck_pomodoro_time_entry_ended_at_started_at"
    )
