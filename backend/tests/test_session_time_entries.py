from datetime import UTC, datetime, timedelta

import pytest

from focusflow_api.models import PomodoroSessionTask, PomodoroTimeEntry
from focusflow_api.services.session_time_entries import get_open_time_entries


# Fábrica local: inserta una tarea de la sesión (PomodoroSessionTask) y la regresa.
# Solo exige la sesión; el título tiene un valor por defecto y lo demás queda vacío.
@pytest.fixture(scope="function")
def make_session_task(db_session):
    def _make(pomodoro_session_id: int, *, task_title: str = "Task A", **fields):
        session_task = PomodoroSessionTask(
            pomodoro_session_id=pomodoro_session_id, task_title=task_title, **fields
        )
        db_session.add(session_task)
        db_session.flush()

        return session_task

    return _make


# Fábrica local: inserta un tramo (PomodoroTimeEntry) de una tarea de la sesión.
# Sin ended_at el tramo queda abierto; con ended_at queda cerrado (debe ser >= started_at).
@pytest.fixture(scope="function")
def make_time_entry(db_session):
    def _make(
        session_task_id: int,
        *,
        started_at: datetime | None = None,
        ended_at: datetime | None = None,
    ):
        time_entry = PomodoroTimeEntry(
            session_task_id=session_task_id,
            started_at=started_at or datetime.now(UTC),
            ended_at=ended_at,
        )
        db_session.add(time_entry)
        db_session.flush()

        return time_entry

    return _make


@pytest.mark.integration
def test_session_without_time_entries_returns_an_empty_list(
    db_session, make_session, make_session_task
):
    session_a = make_session()

    time_entries = get_open_time_entries(db_session, session_a.id)

    assert len(time_entries) == 0


@pytest.mark.integration
def test_session_with_open_time_entry_is_in_list(
    db_session, make_session, make_session_task, make_time_entry
):
    session_a = make_session()

    session_task = make_session_task(session_a.id)

    time_entry = make_time_entry(session_task.id)

    time_entries = get_open_time_entries(db_session, session_a.id)

    assert len(time_entries) == 1

    assert time_entry in time_entries


@pytest.mark.integration
def test_session_with_closed_time_entries_returns_empty_list(
    db_session, make_session, make_session_task, make_time_entry
):
    session_a = make_session()

    session_task = make_session_task(session_a.id)

    make_time_entry(session_task.id, ended_at=datetime.now(UTC) + timedelta(minutes=30))
    make_time_entry(session_task.id, ended_at=datetime.now(UTC) + timedelta(minutes=35))

    time_entries = get_open_time_entries(db_session, session_a.id)

    assert len(time_entries) == 0


@pytest.mark.integration
def test_time_entries_are_not_retrieved_for_foreign_sessions(
    db_session, make_session, make_session_task, make_time_entry
):
    session_a = make_session()
    session_b = make_session()

    session_task = make_session_task(session_a.id)

    make_time_entry(session_task.id)

    session_a_time_entries = get_open_time_entries(db_session, session_a.id)
    assert len(session_a_time_entries) == 1
    session_b_time_entries = get_open_time_entries(db_session, session_b.id)
    assert len(session_b_time_entries) == 0
