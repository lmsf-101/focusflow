from datetime import UTC, datetime, timedelta

from focusflow_api.domain.pomodoro.summary import WorkRound, build_summary


def test_summary_for_one_round():

    started_at = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    work_rounds: list[WorkRound] = [
        WorkRound(0, 25, started_at, started_at + timedelta(minutes=27))
    ]

    output = build_summary(work_rounds)

    assert output.work_rounds_completed == 1
    assert output.work_rounds_planned == 1
    assert output.work_minutes == 27
    assert output.planned_minutes == 25
    assert output.rounds[0].actual_minutes == 27
    assert output.rounds[0].planned_minutes == 25
