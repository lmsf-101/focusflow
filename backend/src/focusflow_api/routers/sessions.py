from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from focusflow_api.db import get_db
from focusflow_api.dependencies import (
    get_current_user,
    get_owned_session,
    get_owned_tasks_or_404,
)
from focusflow_api.domain.pomodoro.engine import PomodoroPlan
from focusflow_api.models import (
    PomodoroSession,
    PomodoroSessionTask,
    PomodoroTimeEntry,
    SessionStatus,
    User,
)
from focusflow_api.schemas import (
    FinishIntervalResponse,
    PlanRequest,
    PlanResponse,
    PomodoroSessionCreate,
    PomodoroSessionRead,
    PomodoroSessionTaskRead,
    PomodoroSessionTaskUpdate,
    PomodoroTimeEntryRead,
)
from focusflow_api.services.session_interval_queries import get_interval
from focusflow_api.services.session_intervals import finish_interval
from focusflow_api.services.session_lifecycle import abandon_session
from focusflow_api.services.session_planning import (
    build_planned_config,
    create_plan_from_request,
    generate_pomodoro_intervals_for_session,
)
from focusflow_api.services.session_tasks import set_session_task_completion
from focusflow_api.services.session_time_entries import start_time_entry_for_task

router = APIRouter(tags=["sessions"], prefix="/sessions")


@router.post("", response_model=PomodoroSessionRead, status_code=201)
def create_session(
    body: PomodoroSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PomodoroSession:

    planned_config = build_planned_config(body.params)

    tasks = get_owned_tasks_or_404(
        db=db, task_ids=[task.task_id for task in body.tasks], user_id=user.id
    )

    tasks_dict = {t.id: t for t in tasks}

    pomodoro_session = PomodoroSession(
        owner_id=user.id,
        mode=body.params.mode,
        status=SessionStatus.ACTIVE,
        planned_config=planned_config,
    )

    db.add(pomodoro_session)
    for t in body.tasks:
        db.add(
            PomodoroSessionTask(
                task_id=t.task_id,
                task_title=tasks_dict[t.task_id].title,
                category_id=tasks_dict[t.task_id].category_id,
                estimate_minutes=t.estimate_minutes,
                pomodoro_session=pomodoro_session,
            )
        )

    db.flush()

    generate_pomodoro_intervals_for_session(
        db=db,
        pomodoro_session_id=pomodoro_session.id,
        plan=planned_config["plan"],
        first_round_started_at=pomodoro_session.started_at,
    )

    db.commit()
    db.refresh(pomodoro_session, ["session_tasks"])

    return pomodoro_session


@router.post("/plan", response_model=PlanResponse)
def plan_session(
    body: PlanRequest,
    user: User = Depends(get_current_user),
) -> PomodoroPlan:

    return create_plan_from_request(body)


@router.post("/{session_id}/quit", response_model=PomodoroSessionRead)
def quit_session(
    db: Session = Depends(get_db),
    pomodoro_session: PomodoroSession = Depends(get_owned_session),
) -> PomodoroSession:

    abandon_session(db, pomodoro_session)

    db.commit()

    return pomodoro_session


@router.post(
    "/{session_id}/tasks/{session_task_id}/start",
    response_model=PomodoroTimeEntryRead,
    status_code=201,
)
def start_time_entry(
    response: Response,
    session_task_id: int,
    db: Session = Depends(get_db),
    pomodoro_session: PomodoroSession = Depends(get_owned_session),
) -> PomodoroTimeEntry:

    session_task = db.get(PomodoroSessionTask, session_task_id)

    if session_task is None or session_task.pomodoro_session_id != pomodoro_session.id:
        raise HTTPException(
            status_code=404, detail="Session task not found in this session"
        )

    pomodoro_time_entry, is_time_entry_new = start_time_entry_for_task(
        db, pomodoro_session, session_task_id
    )

    if not is_time_entry_new:
        response.status_code = status.HTTP_200_OK

    db.commit()
    return pomodoro_time_entry


@router.post(
    "/{session_id}/intervals/{interval_id}/finish",
    response_model=FinishIntervalResponse,
)
def end_round(
    interval_id: int,
    db: Session = Depends(get_db),
    pomodoro_session: PomodoroSession = Depends(get_owned_session),
) -> FinishIntervalResponse:

    # Verificar que exista la ronda de antemano y corresponde a la sesion
    interval = get_interval(
        db=db, interval_id=interval_id, session_id=pomodoro_session.id
    )

    if interval is None:
        raise HTTPException(status_code=404, detail="Interval was not found")

    finished_interval, next_interval = finish_interval(
        db=db, pomodoro_session=pomodoro_session, interval=interval
    )

    db.commit()
    return FinishIntervalResponse(finished=finished_interval, next=next_interval)


@router.patch(
    "/{session_id}/tasks/{session_task_id}",
    response_model=PomodoroSessionTaskRead,
)
def update_session_task(
    body: PomodoroSessionTaskUpdate,
    session_task_id: int,
    db: Session = Depends(get_db),
    pomodoro_session: PomodoroSession = Depends(get_owned_session),
) -> PomodoroSessionTask:

    session_task = db.get(PomodoroSessionTask, session_task_id)

    if session_task is None or session_task.pomodoro_session_id != pomodoro_session.id:
        raise HTTPException(
            status_code=404, detail="Session task not found in this session"
        )

    set_session_task_completion(db, session_task, body.completed)

    db.commit()

    return session_task
