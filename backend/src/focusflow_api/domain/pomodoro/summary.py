from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class WorkRound:
    position: int
    planned_minutes: int
    started_at: datetime
    ended_at: datetime


@dataclass(frozen=True)
class RoundSummary:
    position: int
    planned_minutes: int
    actual_minutes: int


@dataclass(frozen=True)
class SessionSummaryData:
    rounds: tuple[RoundSummary, ...]
    work_minutes: int
    planned_minutes: int
    work_rounds_completed: int
    work_rounds_planned: int


def build_summary(rounds: list[WorkRound]) -> SessionSummaryData:

    rounds_summary_list: list[RoundSummary] = []

    for round in rounds:
        actual_minutes = int((round.ended_at - round.started_at).total_seconds() // 60)

        rounds_summary_list.append(
            RoundSummary(round.position, round.planned_minutes, actual_minutes)
        )

    planned_minutes = sum(round.planned_minutes for round in rounds)
    work_minutes = sum(round.actual_minutes for round in rounds_summary_list)

    return SessionSummaryData(
        tuple(rounds_summary_list), work_minutes, planned_minutes, 1, 1
    )
