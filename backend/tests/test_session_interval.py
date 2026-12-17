from datetime import UTC, datetime, timedelta

import pytest

from focusflow_api.domain.pomodoro.session_enums import IntervalType
from focusflow_api.models import PomodoroInterval
from focusflow_api.services.session_interval_queries import get_open_interval


@pytest.mark.integration
def test_session_without_an_open_interval_returns_None(db_session, make_session):
    session_a = make_session()

    open_interval = get_open_interval(db_session, session_a.id)

    assert open_interval is None


@pytest.mark.integration
def test_session_with_open_interval(db_session, make_session):
    session_a = make_session()

    test_interval = PomodoroInterval(
        pomodoro_session_id=session_a.id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=25,
        started_at=datetime.now(UTC),
    )

    db_session.add(test_interval)
    db_session.flush()

    open_interval = get_open_interval(db_session, session_a.id)

    assert open_interval is not None
    assert open_interval.id == test_interval.id


@pytest.mark.integration
def test_session_with_closed_intervals_returns_None(db_session, make_session):
    session_a = make_session()

    closed_interval_1 = PomodoroInterval(
        pomodoro_session_id=session_a.id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=25,
        started_at=datetime.now(UTC),
        ended_at=datetime.now(UTC) + timedelta(minutes=30),
    )

    closed_interval_2 = PomodoroInterval(
        pomodoro_session_id=session_a.id,
        interval_type=IntervalType.WORK,
        position=1,
        planned_minutes=28,
        started_at=datetime.now(UTC) + timedelta(minutes=5),
        ended_at=datetime.now(UTC) + timedelta(minutes=35),
    )

    db_session.add(closed_interval_1)
    db_session.add(closed_interval_2)
    db_session.flush()

    open_interval = get_open_interval(db_session, session_a.id)

    assert open_interval is None


@pytest.mark.integration
def test_open_interval_is_filtered_by_session(db_session, make_session):
    session_a = make_session()
    session_b = make_session()

    test_interval = PomodoroInterval(
        pomodoro_session_id=session_b.id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=25,
        started_at=datetime.now(UTC),
    )

    db_session.add(test_interval)
    db_session.flush()

    open_interval_for_session_a = get_open_interval(db_session, session_a.id)

    assert open_interval_for_session_a is None

    open_interval_for_session_b = get_open_interval(db_session, session_b.id)

    assert open_interval_for_session_b is not None


@pytest.mark.integration
def test_session_with_multiple_intervals_returns_the_opened_one(
    db_session, make_session
):
    session_a = make_session()

    test_interval = PomodoroInterval(
        pomodoro_session_id=session_a.id,
        interval_type=IntervalType.WORK,
        position=0,
        planned_minutes=25,
        started_at=datetime.now(UTC),
    )

    pending_interval = PomodoroInterval(
        pomodoro_session_id=session_a.id,
        interval_type=IntervalType.WORK,
        position=1,
        planned_minutes=25,
    )

    db_session.add(test_interval)
    db_session.add(pending_interval)
    db_session.flush()

    open_interval = get_open_interval(db_session, session_a.id)

    assert open_interval is not None
    assert open_interval.id == test_interval.id
