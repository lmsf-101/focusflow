from focusflow_api.domain.pomodoro.session_enums import IntervalType


def next_interval_key(
    interval_type: IntervalType, position: int
) -> tuple[IntervalType, int]:

    if interval_type == IntervalType.WORK:
        return (IntervalType.BREAK, position)
    else:
        return (IntervalType.WORK, position + 1)
