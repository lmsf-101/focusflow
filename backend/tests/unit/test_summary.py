from datetime import UTC, datetime, timedelta

from focusflow_api.domain.pomodoro.summary import (
    SessionTaskData,
    WorkRound,
    build_summary,
    build_tasks_summary,
)

STARTED_AT = datetime(2026, 12, 1, 10, 0, tzinfo=UTC)


def test_summary_for_one_round():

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


def test_work_minutes_sums_seconds_before_truncating():

    work_rounds: list[WorkRound] = [
        WorkRound(0, 25, STARTED_AT, STARTED_AT + timedelta(minutes=25, seconds=30)),
        WorkRound(
            1,
            25,
            STARTED_AT + timedelta(minutes=30),
            STARTED_AT + timedelta(minutes=55, seconds=30),
        ),
    ]

    summary = build_summary(work_rounds)

    assert summary.work_minutes == 51

    assert summary.rounds[0].actual_minutes == 25
    assert summary.rounds[1].actual_minutes == 25


def test_task_summary_captures_correct_values():

    test_task = SessionTaskData(1, "Test Task", 30, 28)

    tasks_summary = build_tasks_summary([test_task])

    task1_summary = tasks_summary[0]

    assert task1_summary.session_task_id == test_task.session_task_id
    assert task1_summary.title == test_task.title
    assert task1_summary.actual_minutes == test_task.actual_minutes
    assert task1_summary.estimate_minutes == test_task.estimate_minutes


def test_task_summary_reports_unregistered_time_as_none():

    test_task = SessionTaskData(1, "Test Task", 30, 0)

    tasks_summary = build_tasks_summary([test_task])

    task1_summary = tasks_summary[0]

    assert task1_summary.actual_minutes is None
    assert task1_summary.estimate_minutes == test_task.estimate_minutes
