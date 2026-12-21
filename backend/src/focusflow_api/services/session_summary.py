from typing import Any

from sqlalchemy.orm import Session

from focusflow_api.domain.pomodoro.summary import (
    SessionTaskData,
    WorkRound,
    build_summary,
    build_tasks_summary,
)
from focusflow_api.models import PomodoroInterval, PomodoroSession, PomodoroSessionTask
from focusflow_api.schemas import (
    RoundSummaryResponse,
    SessionSummary,
    TaskSummaryResponse,
)
from focusflow_api.services.session_interval_queries import get_ordered_intervals

SUMMARY_SCHEMA_VERSION = 1


def map_interval_to_work_round(pomodoro_round: PomodoroInterval) -> WorkRound:
    return WorkRound(
        position=pomodoro_round.position,
        planned_minutes=pomodoro_round.planned_minutes,
        started_at=pomodoro_round.started_at,
        ended_at=pomodoro_round.ended_at,
    )


def map_session_task_to_task_data(
    pomodoro_session_task: PomodoroSessionTask,
) -> SessionTaskData:
    return SessionTaskData(
        session_task_id=pomodoro_session_task.id,
        title=pomodoro_session_task.task_title,
        estimate_minutes=pomodoro_session_task.estimate_minutes,
        actual_minutes=pomodoro_session_task.actual_minutes,
    )


def build_session_summary(
    db: Session, pomodoro_session: PomodoroSession
) -> dict[str, Any]:

    intervals_list = get_ordered_intervals(db, pomodoro_session.id)

    work_rounds = [map_interval_to_work_round(interval) for interval in intervals_list]

    task_data_list: list[SessionTaskData] = []

    if pomodoro_session.session_tasks is not None:
        session_tasks = sorted(pomodoro_session.session_tasks, key=lambda t: t.id)

        task_data_list = [
            map_session_task_to_task_data(session_task)
            for session_task in session_tasks
        ]

    round_summary_data = build_summary(work_rounds)

    tasks_summary_data = build_tasks_summary(task_data_list)

    pomodoro_summary = SessionSummary(
        schema_version=SUMMARY_SCHEMA_VERSION,
        work_minutes=round_summary_data.work_minutes,
        planned_minutes=round_summary_data.planned_minutes,
        work_rounds_completed=round_summary_data.work_rounds_completed,
        work_rounds_planned=round_summary_data.work_rounds_planned,
        rounds=[
            RoundSummaryResponse.model_validate(r) for r in round_summary_data.rounds
        ],
        tasks=[TaskSummaryResponse.model_validate(t) for t in tasks_summary_data],
    )

    return pomodoro_summary.model_dump(mode="json")
