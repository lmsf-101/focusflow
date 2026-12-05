from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.session_enums import IntervalType, SessionStatus
from focusflow_api.models import (
    PomodoroInterval,
    PomodoroMode,
    PomodoroSession,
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
def get_session_id(db_session: Session, get_user_id):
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
    db_session.flush()

    return test_pomodoro_session.id


# Prueba válida de Pomodoro Interval
@pytest.mark.integration
def test_pomodoro_interval_for_session(db_session, get_session_id):
    pomodoro_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=25,
        started_at=datetime.now(tz=UTC),
        ended_at=datetime.now(tz=UTC) + timedelta(minutes=20),
    )

    db_session.add(pomodoro_interval)

    db_session.flush()

    assert pomodoro_interval.id is not None
    assert pomodoro_interval.interval_type == "work"


@pytest.mark.integration
def test_pomodoro_interval_fails_if_planned_minutes_is_less_or_equal_than_zero(
    db_session, get_session_id
):
    pomodoro_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=0,
        started_at=datetime.now(tz=UTC),
    )

    with pytest.raises(IntegrityError) as exc_info:
        db_session.add(pomodoro_interval)

        db_session.flush()

    assert (
        exc_info.value.orig.diag.constraint_name
        == "ck_pomodoro_interval_planned_minutes"
    )


@pytest.mark.integration
def test_pomodoro_interval_fails_if_it_has_ended_without_started_first(
    db_session, get_session_id
):
    pomodoro_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=20,
        ended_at=datetime.now(tz=UTC) + timedelta(minutes=5),
    )

    with pytest.raises(IntegrityError) as exc_info:
        db_session.add(pomodoro_interval)
        db_session.flush()

    assert (
        exc_info.value.orig.diag.constraint_name
        == "ck_pomodoro_interval_ended_requires_started"
    )


@pytest.mark.integration
def test_pomodoro_interval_fails_if_started_at_is_at_a_later_date_than_ended_at(
    db_session, get_session_id
):
    pomodoro_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=20,
        started_at=datetime.now(tz=UTC) + timedelta(minutes=20),
        ended_at=datetime.now(tz=UTC),
    )

    with pytest.raises(IntegrityError) as exc_info:
        db_session.add(pomodoro_interval)
        db_session.flush()

    assert (
        exc_info.value.orig.diag.constraint_name
        == "ck_pomodoro_interval_ended_at_started_at"
    )


@pytest.mark.integration
def test_pomodoro_interval_fails_if_unique_constraint_is_not_met(
    db_session, get_session_id
):
    pomodoro_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=20,
    )

    db_session.add(pomodoro_interval)
    db_session.flush()

    duplicate_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=25,
    )

    with pytest.raises(IntegrityError) as exc_info:
        db_session.add(duplicate_interval)
        db_session.flush()

    assert (
        exc_info.value.orig.diag.constraint_name
        == "uq_pomodoro_interval_session_id_interval_type_position"
    )


@pytest.mark.integration
def test_open_pomodoro_interval(db_session, get_session_id):
    pomodoro_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=20,
        started_at=datetime.now(UTC),
    )

    db_session.add(pomodoro_interval)
    db_session.flush()

    assert pomodoro_interval.id is not None
    assert pomodoro_interval.started_at is not None
    assert pomodoro_interval.ended_at is None


@pytest.mark.integration
def test_pomodoro_interval_accepts_same_position_but_different_interval_type(
    db_session, get_session_id
):
    work_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=20,
    )

    db_session.add(work_interval)
    db_session.flush()

    break_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.BREAK,
        position=0,
        planned_minutes=5,
    )

    db_session.add(break_interval)
    db_session.flush()

    assert work_interval.id is not None
    assert break_interval.id is not None


@pytest.mark.integration
def test_pomodoro_interval_accepts_started_at_ended_at_with_same_value(
    db_session, get_session_id
):

    test_datetime = datetime.now(UTC)

    work_interval = PomodoroInterval(
        pomodoro_session_id=get_session_id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=20,
        started_at=test_datetime,
        ended_at=test_datetime,
    )

    db_session.add(work_interval)
    db_session.flush()

    assert work_interval.id is not None

    assert work_interval.started_at == work_interval.ended_at
