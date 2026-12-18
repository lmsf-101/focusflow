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
class SessionSummaryData:
    rounds: tuple[RoundSummary, ...]
    work_minutes: int
    planned_minutes: int
    work_rounds_completed: int
    work_rounds_planned: int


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
