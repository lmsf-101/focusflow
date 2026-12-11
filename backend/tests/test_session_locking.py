from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.sql import delete, select

from focusflow_api.dependencies import get_owned_session
from focusflow_api.domain.pomodoro.session_enums import SessionStatus
from focusflow_api.models import PomodoroMode, PomodoroSession, User
from focusflow_api.security import hash_password

DEFAULTS = {
    "mode": PomodoroMode.CLASSIC,
    "status": SessionStatus.ACTIVE,
    "planned_config": {
        "schema_version": 1,
        "params": {
            "mode": "classic",
            "start_minutes": 25,
            "break_minutes": 5,
            "num_of_rounds": 4,
        },
        "plan": {"work_times": [25, 25, 25, 25], "break_times": [5, 5, 5]},
    },
}


@pytest.mark.integration
def test_get_owned_session_locks_the_session_row(test_engine):
    with Session(test_engine) as setup_db:
        user = User(
            email=f"user_{uuid4().hex}@test.com",
            hashed_password=hash_password("test-123"),
        )
        setup_db.add(user)
        setup_db.flush()

        pomodoro_session = PomodoroSession(owner_id=user.id, **DEFAULTS)

        setup_db.add(pomodoro_session)
        setup_db.commit()

        user_id = user.id
        session_id = pomodoro_session.id

    # Dos conexiones independientes: A toma el candado y B intenta acceder
    A = Session(test_engine)
    B = Session(test_engine)

    try:
        # A bloquea la fila de la sesión y no hace commit, manteniendo el candado
        user_A = A.get(User, user_id)
        _ = get_owned_session(session_id=session_id, db=A, user=user_A)

        # B pide la misma fila con NOWAIT: si está bloqueada, falla en vez de esperar
        session_B_stmnt = (
            select(PomodoroSession)
            .where(PomodoroSession.id == session_id)
            .with_for_update(nowait=True)
        )

        with pytest.raises(OperationalError):
            B.execute(session_B_stmnt)

    finally:
        # Cerrar A y B primero
        A.close()
        B.close()

        # Borrar los datos confirmados (la sesión antes que el usuario, por la FK)
        with Session(test_engine) as cleanup_db:
            cleanup_db.execute(
                delete(PomodoroSession).where(PomodoroSession.id == session_id)
            )
            cleanup_db.execute(delete(User).where(User.id == user_id))

            cleanup_db.commit()
