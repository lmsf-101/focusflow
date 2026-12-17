import pytest

from focusflow_api.domain.pomodoro.interval_order import next_interval_key
from focusflow_api.domain.pomodoro.session_enums import IntervalType


@pytest.mark.parametrize(
    "interval_type, position, expected_value",
    [
        pytest.param(
            IntervalType.WORK, 0, (IntervalType.BREAK, 0), id="work_0_break_0"
        ),
        pytest.param(
            IntervalType.WORK, 3, (IntervalType.BREAK, 3), id="work_3_break_3"
        ),
        pytest.param(
            IntervalType.BREAK, 0, (IntervalType.WORK, 1), id="break_0_work_1"
        ),
        pytest.param(
            IntervalType.BREAK, 2, (IntervalType.WORK, 3), id="break_2_work_3"
        ),
    ],
)
def test_next_interval_key(interval_type: IntervalType, position: int, expected_value):

    assert next_interval_key(interval_type, position) == expected_value
