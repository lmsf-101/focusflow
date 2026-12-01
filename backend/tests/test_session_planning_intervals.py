from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.session_enums import IntervalType, SessionStatus
from focusflow_api.models import (
    PomodoroInterval,
    PomodoroMode,
    PomodoroSession,
    User,
)
from focusflow_api.security import hash_password
from focusflow_api.services.session_planning import (
    generate_pomodoro_intervals_for_session,
)

PLAN = {"work_times": [25, 25, 25, 25], "break_times": [5, 5, 5]}


@pytest.fixture(scope="function")
def get_session_id(db_session: Session) -> int:
    user = User(email="user_test@test.com", hashed_password=hash_password("test-123"))
    db_session.add(user)
    db_session.flush()

    pomodoro_session = PomodoroSession(
        owner_id=user.id,
        mode=PomodoroMode.CLASSIC,
        status=SessionStatus.ACTIVE,
        planned_config={
            "schema_version": 1,
            "params": {
                "mode": "classic",
                "start_minutes": 25,
                "break_minutes": 5,
                "num_of_rounds": 4,
            },
            "plan": PLAN,
        },
    )
    db_session.add(pomodoro_session)
    db_session.flush()

    return pomodoro_session.id


@pytest.mark.integration
def test_generate_intervals_creates_two_n_minus_one_rows(db_session, get_session_id):
    generate_pomodoro_intervals_for_session(
        db=db_session,
        pomodoro_session_id=get_session_id,
        plan=PLAN,
        first_round_started_at=datetime.now(UTC),
    )

    intervals = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == get_session_id
    )

    # 2n-1 = 7 filas: 4 de trabajo y 3 de descanso (no hay descanso tras la última ronda)
    assert len(db_session.scalars(intervals).all()) == 7


@pytest.mark.integration
def test_generate_intervals_last_round_is_work(db_session: Session, get_session_id):
    generate_pomodoro_intervals_for_session(
        db=db_session,
        pomodoro_session_id=get_session_id,
        plan=PLAN,
        first_round_started_at=datetime.now(UTC),
    )
    last_work_interval_stmt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == get_session_id,
        PomodoroInterval.interval_type == IntervalType.WORK,
        PomodoroInterval.position == len(PLAN["work_times"]) - 1,
    )

    assert db_session.scalar(last_work_interval_stmt) is not None

    invalid_break_interval_stmt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == get_session_id,
        PomodoroInterval.interval_type == IntervalType.BREAK,
        PomodoroInterval.position == len(PLAN["break_times"]),
    )

    assert db_session.scalar(invalid_break_interval_stmt) is None
