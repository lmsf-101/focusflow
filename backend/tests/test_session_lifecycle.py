import pytest

from focusflow_api.domain.pomodoro.session_enums import SessionStatus
from focusflow_api.services.session_lifecycle import abandon_session


@pytest.mark.integration
def test_abandon_session_without_open_interval_still_closes_session(
    db_session, make_session
):

    session_a = make_session()

    abandon_session(db_session, session_a)

    assert session_a.status == SessionStatus.ABANDONED
    assert session_a.ended_at is not None
