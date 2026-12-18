from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class WorkRound:
    position: int
    planned_minutes: int
    started_at: datetime | None
    ended_at: datetime | None


@dataclass(frozen=True)
class RoundSummary:
    position: int
    planned_minutes: int
    actual_minutes: int | None


@dataclass(frozen=True)
class SessionTaskData:
    session_task_id: int
    title: str
    estimate_minutes: int | None
    actual_minutes: int


@dataclass(frozen=True)
class SessionSummaryData:
    rounds: tuple[RoundSummary, ...]
    work_minutes: int
    planned_minutes: int
    work_rounds_completed: int
    work_rounds_planned: int


@dataclass(frozen=True)
class TaskSummary:
    session_task_id: int
    title: str
    estimate_minutes: int | None
    actual_minutes: int | None


def build_summary(rounds: list[WorkRound]) -> SessionSummaryData:

    rounds_summary_list: list[RoundSummary] = []
    num_rounds_completed = 0

    for round in rounds:
        actual_minutes = None

        if round.started_at is not None and round.ended_at is not None:
            actual_minutes = int(
                (round.ended_at - round.started_at).total_seconds() // 60
            )

            num_rounds_completed += 1

        rounds_summary_list.append(
            RoundSummary(round.position, round.planned_minutes, actual_minutes)
        )

    planned_minutes = sum(round.planned_minutes for round in rounds)
    work_minutes = sum(
        round.actual_minutes
        for round in rounds_summary_list
        if round.actual_minutes is not None
    )

    return SessionSummaryData(
        tuple(rounds_summary_list),
        work_minutes,
        planned_minutes,
        num_rounds_completed,
        len(rounds),
    )


def build_tasks_summary(tasks: list[SessionTaskData]) -> tuple[TaskSummary, ...]:

    tasks_summary_list: list[TaskSummary] = []

    for task in tasks:
        actual_minutes = None if task.actual_minutes == 0 else task.actual_minutes

        tasks_summary_list.append(
            TaskSummary(
                task.session_task_id, task.title, task.estimate_minutes, actual_minutes
            )
        )

    return tuple(tasks_summary_list)
