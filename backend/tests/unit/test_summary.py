from datetime import UTC, datetime, timedelta

from focusflow_api.domain.pomodoro.summary import WorkRound, build_summary

STARTED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def test_summary_for_one_round():

    STARTED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    work_rounds: list[WorkRound] = [
        WorkRound(0, 25, STARTED_AT, STARTED_AT + timedelta(minutes=27))
    ]

    summary = build_summary(work_rounds)

    assert summary.work_rounds_completed == 1
    assert summary.work_rounds_planned == 1
    assert summary.work_minutes == 27
    assert summary.planned_minutes == 25
    assert summary.rounds[0].actual_minutes == 27
    assert summary.rounds[0].planned_minutes == 25


def test_summary_with_one_finished_and_one_pending_round():
    STARTED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)

    work_rounds: list[WorkRound] = [
        WorkRound(0, 25, STARTED_AT, STARTED_AT + timedelta(minutes=25)),
        WorkRound(1, 25, None, None),
    ]

    summary = build_summary(work_rounds)

    assert summary.work_rounds_completed == 1
    assert summary.work_rounds_planned == 2
    assert summary.work_minutes == 25
    assert summary.planned_minutes == 50

    assert summary.rounds[0].actual_minutes == 25
    assert summary.rounds[0].planned_minutes == 25
    assert summary.rounds[1].actual_minutes is None
    assert summary.rounds[1].planned_minutes == 25


def test_summary_with_no_finished_rounds():

    work_rounds: list[WorkRound] = [
        WorkRound(0, 25, None, None),
    ]

    summary = build_summary(work_rounds)

    assert summary.work_rounds_completed == 0
    assert summary.work_rounds_planned == 1
    assert summary.work_minutes == 0
    assert summary.planned_minutes == 25
