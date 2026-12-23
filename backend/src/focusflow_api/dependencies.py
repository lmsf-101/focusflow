import jwt
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from sqlalchemy.sql import select

from focusflow_api.config import get_settings
from focusflow_api.db import get_db
from focusflow_api.models import (
    Category,
    PomodoroSession,
    PomodoroSessionTask,
    Project,
    Tag,
    Task,
    User,
)

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


def get_current_user(
    token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)
) -> User:

    settings = get_settings()
    headers = {"WWW-Authenticate": "Bearer"}

    try:
        # Decodificación de token
        data = jwt.decode(
            token, key=settings.secret_key, algorithms=[settings.algorithm]
        )
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Unauthorized", headers=headers)
    else:
        sub = data.get("sub")

        if not (sub):
            raise HTTPException(status_code=401, detail="Unauthorized", headers=headers)

        user = db.get(User, int(sub))

        if not user:
            raise HTTPException(status_code=401, detail="Unauthorized", headers=headers)

        return user


def get_owned_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Project:
    return get_owned_model_or_404(db, Project, project_id, user.id)


def get_owned_category(
    category_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Category:
    return get_owned_model_or_404(db, Category, category_id, user.id)


def get_owned_task(
    task_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Task:
    return get_owned_model_or_404(db, Task, task_id, user.id)


def get_owned_tag(
    tag_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Tag:
    return get_owned_model_or_404(db, Tag, tag_id, user.id)


def get_owned_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> PomodoroSession:

    stmnt = (
        select(PomodoroSession)
        .where(PomodoroSession.id == session_id, PomodoroSession.owner_id == user.id)
        .with_for_update()
    )

    pomodoro_session = db.execute(stmnt).scalar_one_or_none()

    if pomodoro_session is None:
        raise HTTPException(status_code=404, detail="Pomodoro Session was not found")

    return pomodoro_session


def get_owned_model_or_404[T](
    db: Session, model: type[T], obj_id: int, user_id: int
) -> T:

    stmt = select(model).where(model.id == obj_id, model.owner_id == user_id)

    result = db.execute(stmt).scalar_one_or_none()

    if not result:
        raise HTTPException(status_code=404, detail=f"{model.__name__} not found")
    return result


def get_owned_tags_or_404(db: Session, tag_ids: list[int], user_id: int) -> list[Tag]:

    if not tag_ids:
        return []

    unique_ids = set(tag_ids)

    user_tags_stmt = select(Tag).where(Tag.owner_id == user_id, Tag.id.in_(unique_ids))
    user_tags_list = db.execute(user_tags_stmt).scalars().all()

    if len(unique_ids) != len(user_tags_list):
        raise HTTPException(status_code=404, detail="One or more tags was not found.")

    return user_tags_list


def get_owned_tasks_or_404(
    db: Session, task_ids: list[int], user_id: int
) -> list[Task]:

    if not task_ids:
        return []

    unique_ids = set(task_ids)

    user_tasks_stmt = select(Task).where(
        Task.owner_id == user_id, Task.id.in_(unique_ids)
    )
    user_tasks_list = db.execute(user_tasks_stmt).scalars().all()

    if len(unique_ids) != len(user_tasks_list):
        raise HTTPException(status_code=404, detail="One or more tasks was not found.")

    return user_tasks_list


def get_session_task_or_404(
    session_task_id: int,
    db: Session = Depends(get_db),
    pomodoro_session: PomodoroSession = Depends(get_owned_session),
) -> PomodoroSessionTask:
    pomodoro_session_task = db.get(PomodoroSessionTask, session_task_id)

    if (
        pomodoro_session_task is None
        or pomodoro_session_task.pomodoro_session_id != pomodoro_session.id
    ):
        raise HTTPException(
            status_code=404, detail="Session task not found in this session"
        )

    return pomodoro_session_task
