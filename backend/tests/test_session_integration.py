from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from focusflow_api.domain.pomodoro.session_enums import IntervalType, SessionStatus
from focusflow_api.models import (
    PomodoroInterval,
    PomodoroSession,
    PomodoroSessionTask,
    PomodoroTimeEntry,
)
from focusflow_api.services.session_interval_queries import (
    get_interval_by_key,
    get_open_interval,
)


# Fábrica: crea una sesión (POST) con una tarea e inserta, con db_session, un tramo
# abierto que empezó hace `elapsed`. Regresa (sesión creada en JSON, tramo).
@pytest.fixture(scope="function")
def make_session_with_open_time_entry(client: TestClient, make_task, db_session):
    def _make(
        headers: dict[str, str],
        *,
        elapsed: timedelta = timedelta(seconds=0),
    ) -> tuple[dict, PomodoroTimeEntry]:
        task = make_task(headers)

        session_input = {
            "params": {
                "mode": "classic",
                "start_minutes": 25,
                "break_minutes": 5,
                "num_of_rounds": 4,
            },
            "tasks": [{"task_id": task["id"], "estimate_minutes": 25}],
        }

        created_session = client.post(
            "/sessions", json=session_input, headers=headers
        ).json()

        time_entry = PomodoroTimeEntry(
            session_task_id=created_session["session_tasks"][0]["id"],
            started_at=datetime.now(UTC) - elapsed,
        )

        db_session.add(time_entry)
        db_session.flush()

        return created_session, time_entry

    return _make


@pytest.mark.integration
def test_create_session_returns_planned_config_copied_tasks_and_created_intervals(
    client: TestClient, auth_headers, make_task, make_category, db_session
):
    john = auth_headers("john@example.com")
    john_task = make_task(john, title="Task A")
    john_category = make_category(john)

    john_task_with_category = make_task(
        john, title="Task B", category_id=john_category["id"]
    )

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }
    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
        {"task_id": john_task_with_category["id"]},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    session_post_request = client.post("/sessions", json=session_input, headers=john)

    assert session_post_request.status_code == 201

    pomodoro_session = session_post_request.json()

    assert pomodoro_session["status"] == "active"
    assert pomodoro_session["mode"] == "classic"
    assert pomodoro_session["ended_at"] is None

    planned_config = pomodoro_session["planned_config"]

    assert planned_config["schema_version"] == 1
    assert planned_config["params"] == params

    assert planned_config["plan"]["work_times"] == [25, 25, 25, 25]
    assert planned_config["plan"]["break_times"] == [5, 5, 5]

    rows = {row["task_title"]: row for row in pomodoro_session["session_tasks"]}

    assert set(rows) == {"Task A", "Task B"}

    for task in rows.values():
        assert task["actual_minutes"] == 0
        assert task["completed"] is False

    task_a = rows["Task A"]
    assert task_a["task_id"] == john_task["id"]
    assert task_a["category_id"] is None
    assert task_a["estimate_minutes"] == 25

    task_b = rows["Task B"]
    assert task_b["task_id"] == john_task_with_category["id"]
    assert task_b["category_id"] == john_category["id"]
    assert task_b["estimate_minutes"] is None

    pomodoro_intervals_stmt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == pomodoro_session["id"]
    )

    intervals_list = db_session.scalars(pomodoro_intervals_stmt).all()

    assert len(intervals_list) == len(planned_config["plan"]["work_times"]) + len(
        planned_config["plan"]["break_times"]
    )

    for interval in intervals_list:
        if (interval.interval_type, interval.position) == (IntervalType.WORK, 0):
            pomo_session = db_session.get(PomodoroSession, pomodoro_session["id"])
            assert interval.started_at == pomo_session.started_at
        else:
            assert interval.started_at is None


@pytest.mark.integration
def test_create_session_fails_if_user_doesnt_provide_credentials(client: TestClient):

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_input = {"params": params}

    session_post_request = client.post("/sessions", json=session_input)

    assert session_post_request.status_code == 401


@pytest.mark.integration
def test_create_session_fails_if_user_provides_non_owned_task(
    client: TestClient, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john, title="Task A")

    jane = auth_headers("jane@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }
    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    session_post_request = client.post("/sessions", json=session_input, headers=jane)

    assert session_post_request.status_code == 404


@pytest.mark.integration
def test_create_session_fails_if_params_are_invalid(
    client: TestClient, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    jane = auth_headers("jane@example.com")
    john_task = make_task(john, title="Task A")

    params = {
        "mode": "incremental",
        "start_minutes": 25,
        "cap_minutes": 5,
        "growth": 2,
        "num_of_rounds": 3,
    }

    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    session_post_request = client.post("/sessions", json=session_input, headers=jane)

    assert session_post_request.status_code == 422

    response_body = session_post_request.json()

    detail = response_body["detail"][0]

    assert detail["type"] == "pomodoro_validation_error"


@pytest.mark.integration
@pytest.mark.parametrize(
    "extra_body",
    [
        pytest.param({}, id="without_task_key"),
        pytest.param({"tasks": []}, id="empty_task_list"),
    ],
)
def test_create_session_without_tasks(client: TestClient, auth_headers, extra_body):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_input = {"params": params, **extra_body}

    session_post_request = client.post("/sessions", json=session_input, headers=john)

    assert session_post_request.status_code == 201

    session_json = session_post_request.json()

    assert session_json["session_tasks"] == []
    assert session_json["status"] == "active"

    planned_config = session_json["planned_config"]

    assert planned_config["params"] == params


@pytest.mark.integration
def test_create_session_fails_if_tasks_are_duplicated(
    client: TestClient, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john, title="Task A")

    task_id = john_task["id"]

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_input = {
        "params": params,
        "tasks": [{"task_id": task_id}, {"task_id": task_id}],
    }

    session_post_request = client.post("/sessions", json=session_input, headers=john)

    assert session_post_request.status_code == 422

    detail = session_post_request.json()["detail"][0]

    assert detail["type"] == "value_error"
    assert detail["loc"] == ["body"]

    assert "duplicated tasks" in detail["msg"].lower()


@pytest.mark.integration
@pytest.mark.parametrize(
    "estimate_minutes",
    [
        pytest.param(0, id="zero"),
        pytest.param(-5, id="negative"),
    ],
)
def test_create_session_fails_if_estimate_minutes_is_invalid(
    client: TestClient, auth_headers, make_task, estimate_minutes
):
    john = auth_headers("john@example.com")
    john_task = make_task(john, title="Task A")
    task_id = john_task["id"]

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [{"task_id": task_id, "estimate_minutes": estimate_minutes}]

    session_input = {"params": params, "tasks": session_tasks}

    session_post_request = client.post("/sessions", json=session_input, headers=john)

    assert session_post_request.status_code == 422

    detail = session_post_request.json()["detail"][0]
    assert detail["type"] == "greater_than"
    assert detail["loc"] == ["body", "tasks", 0, "estimate_minutes"]


@pytest.mark.integration
def test_quit_session(client: TestClient, auth_headers, make_task):

    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    john_session = create_session_request.json()

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    quit_session_json = quit_session_request.json()

    assert quit_session_json["status"] == "abandoned"
    assert quit_session_json["ended_at"] is not None

    assert len(quit_session_json["session_tasks"]) == 1
    assert quit_session_json["session_tasks"][0]["task_id"] == john_task["id"]
    assert quit_session_json["session_tasks"][0]["task_title"] == john_task["title"]


@pytest.mark.integration
def test_quit_session_closes_only_the_open_interval(
    client: TestClient, auth_headers, db_session
):
    john = auth_headers("john@example.com")
    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    john_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = john_session_request.json()

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    intervals_stmnt = select(PomodoroInterval).where(
        PomodoroInterval.pomodoro_session_id == john_session["id"]
    )

    intervals_list = db_session.scalars(intervals_stmnt).all()

    assert len(intervals_list) == 7

    ended_session = db_session.get(PomodoroSession, john_session["id"])

    for interval in intervals_list:
        if (interval.interval_type, interval.position) == (IntervalType.WORK, 0):
            # Verificar que la primera ronda en curso se cerró, junto con la sesión al llamar endpoint de quit
            assert interval.ended_at is not None
            assert interval.ended_at == ended_session.ended_at
        else:
            # Verificar que las demás rondas no se tocaron
            assert interval.started_at is None
            assert interval.ended_at is None


@pytest.mark.integration
def test_quit_session_adds_whole_minutes_of_the_time_entry_to_the_session_task(
    client: TestClient, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    EXPECTED_SESSION_TASK_ACTUAL_MINUTES = 5

    john_session, _ = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=EXPECTED_SESSION_TASK_ACTUAL_MINUTES, seconds=58),
    )

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    ended_session_task = quit_session_request.json()["session_tasks"][0]

    assert ended_session_task["actual_minutes"] == EXPECTED_SESSION_TASK_ACTUAL_MINUTES


@pytest.mark.integration
def test_quit_session_sums_seconds_of_all_time_entries_before_truncating(
    client: TestClient, auth_headers, db_session, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, open_time_entry = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=3, seconds=30),
    )

    closed_started_at = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)

    closed_time_entry = PomodoroTimeEntry(
        session_task_id=open_time_entry.session_task_id,
        started_at=closed_started_at,
        ended_at=closed_started_at + timedelta(minutes=3, seconds=30),
    )

    db_session.add(closed_time_entry)
    db_session.flush()

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    ended_session_task = quit_session_request.json()["session_tasks"][0]

    assert ended_session_task["actual_minutes"] == 7


@pytest.mark.integration
def test_quit_session_deletes_the_session_time_entries(
    client: TestClient, auth_headers, db_session, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, _ = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=3, seconds=50),
    )

    time_entries = db_session.scalars(select(PomodoroTimeEntry)).all()

    assert len(time_entries) == 1

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    time_entries = db_session.scalars(select(PomodoroTimeEntry)).all()

    assert len(time_entries) == 0


@pytest.mark.integration
def test_trying_to_quit_session_twice_results_in_error(
    client: TestClient, auth_headers
):

    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_input = {"params": params}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    john_session_id = create_session_request.json()["id"]

    first_quit = client.post(f"/sessions/{john_session_id}/quit", headers=john)

    assert first_quit.status_code == 200

    second_quit = client.post(f"/sessions/{john_session_id}/quit", headers=john)

    assert second_quit.status_code == 409
    assert (
        second_quit.json()["detail"]
        == "Event 'quit_session' is not allowed in state 'abandoned'"
    )


@pytest.mark.integration
def test_quit_session_fails_if_user_does_not_own_session(
    client: TestClient, auth_headers
):

    john = auth_headers("john@example.com")
    jane = auth_headers("jane@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_input = {"params": params}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    john_session_id = create_session_request.json()["id"]

    jane_quit_request = client.post(f"/sessions/{john_session_id}/quit", headers=jane)

    assert jane_quit_request.status_code == 404


@pytest.mark.integration
def test_quit_session_fails_without_user_credentials(client: TestClient, auth_headers):
    john = auth_headers("john@example.com")
    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_input = {"params": params}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    john_session_id = create_session_request.json()["id"]

    quit_request_with_no_header = client.post(f"/sessions/{john_session_id}/quit")

    assert quit_request_with_no_header.status_code == 401


@pytest.mark.integration
def test_start_time_entry_endpoint(client: TestClient, auth_headers, make_task):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    new_session = create_session_request.json()
    session_task = new_session["session_tasks"][0]

    create_time_entry_request = client.post(
        f"/sessions/{new_session['id']}/tasks/{session_task['id']}/start", headers=john
    )

    assert create_time_entry_request.status_code == 201

    created_time_entry = create_time_entry_request.json()

    assert created_time_entry["session_task_id"] == session_task["id"]
    assert created_time_entry["started_at"] is not None
    assert created_time_entry["ended_at"] is None


@pytest.mark.integration
def test_start_time_entry_fails_if_task_is_foreign(
    client: TestClient, auth_headers, make_task, db_session
):
    john = auth_headers("john@example.com")
    jane = auth_headers("jane@example.com")
    john_task = make_task(john)
    jane_task = make_task(jane)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    john_session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]
    jane_session_tasks = [
        {"task_id": jane_task["id"], "estimate_minutes": 25},
    ]

    john_session_input = {"params": params, "tasks": john_session_tasks}
    jane_session_input = {"params": params, "tasks": jane_session_tasks}

    john_create_session_request = client.post(
        "/sessions", json=john_session_input, headers=john
    )
    jane_create_session_request = client.post(
        "/sessions", json=jane_session_input, headers=jane
    )

    john_session = john_create_session_request.json()
    jane_task = jane_create_session_request.json()["session_tasks"][0]

    bad_time_entry_request = client.post(
        f"/sessions/{john_session['id']}/tasks/{jane_task['id']}/start", headers=john
    )

    assert bad_time_entry_request.status_code == 404

    validation_stmnt = select(PomodoroTimeEntry).where(
        PomodoroTimeEntry.session_task_id == jane_task["id"]
    )

    assert len(db_session.scalars(validation_stmnt).all()) == 0


@pytest.mark.integration
def test_start_time_entry_returns_the_same_one_if_called_twice(
    client: TestClient, auth_headers, make_task, db_session
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    new_session = create_session_request.json()
    session_task = new_session["session_tasks"][0]

    first_time_entry_request = client.post(
        f"/sessions/{new_session['id']}/tasks/{session_task['id']}/start", headers=john
    )
    second_time_entry_request = client.post(
        f"/sessions/{new_session['id']}/tasks/{session_task['id']}/start", headers=john
    )

    assert first_time_entry_request.status_code == 201
    assert second_time_entry_request.status_code == 200

    first_time_entry = first_time_entry_request.json()
    second_time_entry = second_time_entry_request.json()

    assert first_time_entry["id"] == second_time_entry["id"]

    time_entries_stmnt = select(PomodoroTimeEntry).where(
        PomodoroTimeEntry.session_task_id == session_task["id"]
    )

    assert len(db_session.scalars(time_entries_stmnt).all()) == 1


@pytest.mark.integration
def test_start_time_entry_fails_after_user_quit_session(
    client: TestClient, auth_headers, make_task, db_session
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [
        {"task_id": john_task["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    john_session = create_session_request.json()
    session_task = john_session["session_tasks"][0]

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    create_time_entry_request = client.post(
        f"/sessions/{john_session['id']}/tasks/{session_task['id']}/start", headers=john
    )

    assert create_time_entry_request.status_code == 409

    time_entries_stmnt = select(PomodoroTimeEntry).where(
        PomodoroTimeEntry.session_task_id == session_task["id"]
    )

    assert len(db_session.scalars(time_entries_stmnt).all()) == 0


@pytest.mark.integration
def test_start_time_entry_for_one_task_automatically_ends_any_current_open_tasks(
    client: TestClient, auth_headers, make_task, db_session
):
    john = auth_headers("john@example.com")
    task1 = make_task(john)
    task2 = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [
        {"task_id": task1["id"], "estimate_minutes": 25},
        {"task_id": task2["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    new_session = create_session_request.json()
    session_task1 = new_session["session_tasks"][0]
    session_task2 = new_session["session_tasks"][1]

    first_time_entry_request = client.post(
        f"/sessions/{new_session['id']}/tasks/{session_task1['id']}/start", headers=john
    )
    assert first_time_entry_request.status_code == 201

    second_time_entry_request = client.post(
        f"/sessions/{new_session['id']}/tasks/{session_task2['id']}/start", headers=john
    )
    assert second_time_entry_request.status_code == 201

    first_task_stmnt = select(PomodoroTimeEntry).where(
        PomodoroTimeEntry.session_task_id == session_task1["id"]
    )
    second_task_stmnt = select(PomodoroTimeEntry).where(
        PomodoroTimeEntry.session_task_id == session_task2["id"]
    )

    first_task = db_session.scalar(first_task_stmnt)
    second_task = db_session.scalar(second_task_stmnt)

    assert first_task.ended_at is not None
    assert first_task.ended_at == second_task.started_at

    assert second_task.ended_at is None


@pytest.mark.integration
def test_finish_work_round_opens_break_round(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    session_input = {"params": params}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    new_session = create_session_request.json()

    interval = get_open_interval(db_session, new_session["id"])
    interval_id = interval.id

    finish_round_request = client.post(
        f"/sessions/{new_session['id']}/intervals/{interval_id}/finish", headers=john
    )

    assert finish_round_request.status_code == 200

    finish_round_data = finish_round_request.json()

    assert finish_round_data["finished"]["id"] == interval_id
    assert finish_round_data["next"]["interval_type"] == IntervalType.BREAK
    assert finish_round_data["next"]["position"] == 0
    assert finish_round_data["next"]["started_at"] is not None
    assert (
        finish_round_data["next"]["started_at"]
        == finish_round_data["finished"]["ended_at"]
    )


@pytest.mark.integration
def test_finish_round_closes_open_time_entries(
    client: TestClient, db_session, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    EXPECTED_MINUTES = 5

    john_session, time_entry = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=EXPECTED_MINUTES, seconds=58),
    )

    interval = get_open_interval(db_session, john_session["id"])
    interval_id = interval.id

    finish_round_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{interval_id}/finish", headers=john
    )

    assert finish_round_request.status_code == 200

    finished_interval = db_session.get(PomodoroInterval, interval_id)

    assert finished_interval.ended_at is not None

    closed_time_entry = db_session.get(PomodoroTimeEntry, time_entry.id)

    assert closed_time_entry is not None
    assert closed_time_entry.ended_at == finished_interval.ended_at

    john_task = db_session.get(
        PomodoroSessionTask, john_session["session_tasks"][0]["id"]
    )

    assert john_task.actual_minutes == 0


@pytest.mark.integration
def test_finish_break_round_opens_new_work_round(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()

    # La sesión nace con el trabajo 0 en curso: se termina para que se abra el descanso 0
    work_interval = get_open_interval(db_session, john_session["id"])

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )

    assert finish_work_request.status_code == 200

    break_interval = finish_work_request.json()["next"]
    break_interval_id = break_interval["id"]

    finish_break_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{break_interval_id}/finish",
        headers=john,
    )

    assert finish_break_request.status_code == 200
    finish_break_data = finish_break_request.json()

    assert finish_break_data["finished"]["id"] == break_interval_id

    assert finish_break_data["next"]["interval_type"] == IntervalType.WORK
    assert finish_break_data["next"]["position"] == 1

    assert finish_break_data["next"]["started_at"] is not None
    assert (
        finish_break_data["next"]["started_at"]
        == finish_break_data["finished"]["ended_at"]
    )


@pytest.mark.integration
def test_time_entry_fails_during_a_break_round(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    tasks = [
        {
            "task_id": john_task["id"],
            "estimate_minutes": 25,
        }
    ]

    create_session_request = client.post(
        "/sessions", json={"params": params, "tasks": tasks}, headers=john
    )

    john_session = create_session_request.json()
    john_session_task_id = john_session["session_tasks"][0]["id"]

    work_interval = get_open_interval(db_session, john_session["id"])

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )

    assert finish_work_request.status_code == 200

    start_task_on_break_request = client.post(
        f"/sessions/{john_session['id']}/tasks/{john_session_task_id}/start",
        headers=john,
    )

    assert start_task_on_break_request.status_code == 409


@pytest.mark.integration
def test_finish_request_with_non_existent_interval_returns_404(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    RANDOM_INTERVAL_ID = -9

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{RANDOM_INTERVAL_ID}/finish",
        headers=john,
    )

    assert finish_work_request.status_code == 404


@pytest.mark.integration
def test_finish_request_for_different_session_returns_404(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    create_session_1_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    create_session_2_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    session_1 = create_session_1_request.json()
    session_2 = create_session_2_request.json()

    session_interval_2 = get_open_interval(db_session, session_2["id"])

    finish_work_request = client.post(
        f"/sessions/{session_1['id']}/intervals/{session_interval_2.id}/finish",
        headers=john,
    )

    assert finish_work_request.status_code == 404


@pytest.mark.integration
def test_finish_request_for_an_inactive_session_returns_409(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()

    # Recuperar el intervalo creado
    work_interval = get_open_interval(db_session, john_session["id"])

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )

    assert finish_work_request.status_code == 409


@pytest.mark.integration
def test_finish_request_fails_when_trying_to_end_break_round_without_starting_it_first(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()

    # Recuperar el intervalo de descanso
    break_interval = get_interval_by_key(
        db=db_session,
        session_id=john_session["id"],
        interval_type=IntervalType.BREAK,
        position=0,
    )

    bad_finish_break_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{break_interval.id}/finish",
        headers=john,
    )

    assert bad_finish_break_request.status_code == 409


@pytest.mark.integration
def test_finish_request_for_the_same_round_is_idempotent(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()
    work_interval = get_open_interval(db_session, john_session["id"])

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )

    assert finish_work_request.status_code == 200

    first_request_data = finish_work_request.json()

    duplicated_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )

    assert duplicated_request.status_code == 200

    duplicated_request_data = duplicated_request.json()

    assert (
        first_request_data["finished"]["ended_at"]
        == duplicated_request_data["finished"]["ended_at"]
    )
    assert first_request_data["next"]["id"] == duplicated_request_data["next"]["id"]
    assert (
        first_request_data["next"]["started_at"]
        == duplicated_request_data["next"]["started_at"]
    )


@pytest.mark.integration
def test_finish_request_for_last_round_completes_session(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 1,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()
    work_interval = get_open_interval(db_session, john_session["id"])

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )
    assert finish_work_request.status_code == 200

    finished_round = finish_work_request.json()["finished"]
    next_round = finish_work_request.json()["next"]

    john_pomodoro_session_stmt = select(PomodoroSession).where(
        PomodoroSession.id == john_session["id"]
    )

    john_pomodoro_session = db_session.scalar(john_pomodoro_session_stmt)

    assert next_round is None
    assert finished_round["ended_at"] is not None

    assert john_pomodoro_session.status == SessionStatus.COMPLETED
    assert john_pomodoro_session.ended_at is not None


@pytest.mark.integration
def test_finish_request_for_last_round_adds_time_entries_for_session_task(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 1,
    }

    session_tasks_input = [{"task_id": john_task["id"], "estimate_minutes": 25}]

    create_session_request = client.post(
        "/sessions", json={"params": params, "tasks": session_tasks_input}, headers=john
    )

    john_session = create_session_request.json()

    time_entry = PomodoroTimeEntry(
        session_task_id=john_session["session_tasks"][0]["id"],
        started_at=datetime.now(UTC)
        - timedelta(
            minutes=5,
            seconds=55,
        ),
    )

    db_session.add(time_entry)
    db_session.flush()

    get_time_entries_stmnt = select(PomodoroTimeEntry)

    time_entries_list = db_session.execute(get_time_entries_stmnt).scalars().all()

    assert len(time_entries_list) == 1

    work_interval = get_open_interval(db_session, john_session["id"])

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )
    assert finish_work_request.status_code == 200

    get_task_stmnt = select(PomodoroSessionTask).where(
        PomodoroSessionTask.id == john_session["session_tasks"][0]["id"]
    )

    updated_task = db_session.scalar(get_task_stmnt)
    assert updated_task.actual_minutes == 5

    time_entries_list = db_session.execute(get_time_entries_stmnt).scalars().all()

    assert len(time_entries_list) == 0


@pytest.mark.integration
def test_duplicated_finish_request_for_last_round_is_idempotent(
    client: TestClient, db_session, auth_headers
):
    john = auth_headers("john@example.com")

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 1,
    }

    create_session_request = client.post(
        "/sessions", json={"params": params}, headers=john
    )

    john_session = create_session_request.json()
    work_interval = get_open_interval(db_session, john_session["id"])

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )
    assert finish_work_request.status_code == 200

    finish_work_json = finish_work_request.json()

    finished_round_1 = finish_work_json["finished"]
    next_round_1 = finish_work_json["next"]

    duplicated_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )
    assert duplicated_request.status_code == 200

    duplicated_json = duplicated_request.json()

    finished_round_2 = duplicated_json["finished"]
    next_round_2 = duplicated_json["next"]

    assert next_round_1 is None
    assert next_round_2 is None
    assert finished_round_1["ended_at"] == finished_round_2["ended_at"]


@pytest.mark.integration
def test_finish_request_for_last_round_saves_summary(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 1,
    }

    session_tasks_input = [{"task_id": john_task["id"], "estimate_minutes": 30}]

    create_session_request = client.post(
        "/sessions", json={"params": params, "tasks": session_tasks_input}, headers=john
    )

    john_session = create_session_request.json()

    time_entry = PomodoroTimeEntry(
        session_task_id=john_session["session_tasks"][0]["id"],
        started_at=datetime.now(UTC)
        - timedelta(
            minutes=5,
            seconds=50,
        ),
    )

    db_session.add(time_entry)

    work_interval = get_open_interval(db_session, john_session["id"])

    work_interval.started_at = datetime.now(UTC) - timedelta(minutes=26, seconds=20)

    db_session.flush()

    finish_work_request = client.post(
        f"/sessions/{john_session['id']}/intervals/{work_interval.id}/finish",
        headers=john,
    )
    assert finish_work_request.status_code == 200

    john_pomodoro_session_stmt = select(PomodoroSession).where(
        PomodoroSession.id == john_session["id"]
    )

    john_pomodoro_session = db_session.scalar(john_pomodoro_session_stmt)

    expected_json = {
        "schema_version": 1,
        "work_minutes": 26,
        "planned_minutes": 25,
        "work_rounds_completed": 1,
        "work_rounds_planned": 1,
        "rounds": [
            {"position": 0, "planned_minutes": 25, "actual_minutes": 26},
        ],
        "tasks": [
            {
                "session_task_id": john_session["session_tasks"][0]["id"],
                "title": john_task["title"],
                "estimate_minutes": 30,
                "actual_minutes": 5,
            },
        ],
    }

    assert john_pomodoro_session.summary is not None
    assert john_pomodoro_session.summary == expected_json


@pytest.mark.integration
def test_quit_request_saves_summary(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    session_tasks_input = [{"task_id": john_task["id"], "estimate_minutes": 25}]

    create_session_request = client.post(
        "/sessions", json={"params": params, "tasks": session_tasks_input}, headers=john
    )

    john_session = create_session_request.json()

    work_interval = get_open_interval(db_session, john_session["id"])

    work_interval.started_at = datetime.now(UTC) - timedelta(minutes=10, seconds=30)

    db_session.flush()

    abandon_session_request = client.post(
        f"/sessions/{john_session['id']}/quit",
        headers=john,
    )
    assert abandon_session_request.status_code == 200

    john_pomodoro_session_stmt = select(PomodoroSession).where(
        PomodoroSession.id == john_session["id"]
    )

    john_pomodoro_session = db_session.scalar(john_pomodoro_session_stmt)

    expected_json = {
        "schema_version": 1,
        "work_minutes": 10,
        "planned_minutes": 50,
        "work_rounds_completed": 1,
        "work_rounds_planned": 2,
        "rounds": [
            {"position": 0, "planned_minutes": 25, "actual_minutes": 10},
            {"position": 1, "planned_minutes": 25, "actual_minutes": None},
        ],
        "tasks": [
            {
                "session_task_id": john_session["session_tasks"][0]["id"],
                "title": john_task["title"],
                "estimate_minutes": 25,
                "actual_minutes": None,
            },
        ],
    }

    assert john_pomodoro_session.summary is not None
    assert john_pomodoro_session.summary == expected_json


@pytest.mark.integration
def test_mark_session_task_as_completed(
    client: TestClient, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, time_entry = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=5, seconds=30),
    )

    task_id = john_session["session_tasks"][0]["id"]

    mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{task_id}",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_request.status_code == 200

    mark_task_json = mark_task_request.json()

    assert mark_task_json["completed"] == True

    assert time_entry.ended_at is not None


@pytest.mark.integration
def test_mark_session_task_as_completed_leaves_other_time_entries_intact(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    task_A = make_task(john)
    task_B = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 4,
    }

    session_tasks = [
        {"task_id": task_A["id"], "estimate_minutes": 25},
        {"task_id": task_B["id"], "estimate_minutes": 25},
    ]

    session_input = {"params": params, "tasks": session_tasks}

    create_session_request = client.post("/sessions", json=session_input, headers=john)

    john_session = create_session_request.json()
    session_task_1 = john_session["session_tasks"][0]
    session_task_2 = john_session["session_tasks"][1]

    start_B_request = client.post(
        f"/sessions/{john_session['id']}/tasks/{session_task_2['id']}/start",
        headers=john,
    )

    mark_task_A_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{session_task_1['id']}",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_A_request.status_code == 200

    start_B_json = start_B_request.json()
    time_entry_B = db_session.get(PomodoroTimeEntry, start_B_json["id"])

    assert time_entry_B.ended_at is None


@pytest.mark.integration
def test_mark_nonexistent_session_task_returns_404(
    client: TestClient, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, _ = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=5, seconds=30),
    )

    mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/999999999",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_request.status_code == 404


@pytest.mark.integration
def test_mark_foreign_session_task_returns_404(
    client: TestClient, db_session, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")
    jane = auth_headers("jane@example.com")

    john_session, _ = make_session_with_open_time_entry(
        john,
    )

    jane_session, _ = make_session_with_open_time_entry(
        jane,
        elapsed=timedelta(minutes=5, seconds=30),
    )

    jane_session_task = jane_session["session_tasks"][0]

    mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{jane_session_task['id']}",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_request.status_code == 404

    jane_task = db_session.get(PomodoroSessionTask, jane_session_task["id"])

    assert jane_task.completed == False


@pytest.mark.integration
def test_unmark_session_task_does_not_open_a_time_entry(
    client: TestClient, db_session, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, time_entry = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=5, seconds=30),
    )

    task_id = john_session["session_tasks"][0]["id"]

    mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{task_id}",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_request.status_code == 200

    unmark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{task_id}",
        json={"completed": False},
        headers=john,
    )

    assert unmark_task_request.status_code == 200

    unmark_task_json = unmark_task_request.json()

    assert unmark_task_json["completed"] == False

    assert time_entry.ended_at is not None

    get_time_entries_stmnt = select(PomodoroTimeEntry).where(
        PomodoroTimeEntry.session_task_id == time_entry.session_task_id
    )

    time_entries_list = db_session.scalars(get_time_entries_stmnt).all()

    assert len(time_entries_list) == 1


@pytest.mark.integration
def test_mark_session_task_works_in_an_abandoned_session(
    client: TestClient, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, _ = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=5, seconds=30),
    )
    task_id = john_session["session_tasks"][0]["id"]

    quit_session_request = client.post(
        f"/sessions/{john_session['id']}/quit", headers=john
    )

    assert quit_session_request.status_code == 200
    assert quit_session_request.json()["status"] == "abandoned"

    mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{task_id}",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_request.status_code == 200

    assert mark_task_request.json()["completed"] == True


@pytest.mark.integration
def test_mark_session_task_twice_keeps_the_same_ended_at(
    client: TestClient, auth_headers, make_session_with_open_time_entry
):
    john = auth_headers("john@example.com")

    john_session, time_entry = make_session_with_open_time_entry(
        john,
        elapsed=timedelta(minutes=5, seconds=30),
    )
    task_id = john_session["session_tasks"][0]["id"]

    first_mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{task_id}",
        json={"completed": True},
        headers=john,
    )

    assert first_mark_task_request.status_code == 200

    first_request_ended_at = time_entry.ended_at

    assert first_request_ended_at is not None

    second_mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{task_id}",
        json={"completed": True},
        headers=john,
    )

    assert second_mark_task_request.status_code == 200
    assert second_mark_task_request.json()["completed"] == True

    assert time_entry.ended_at == first_request_ended_at


@pytest.mark.integration
def test_time_entry_fails_if_task_is_marked_as_completed(
    client: TestClient, db_session, auth_headers, make_task
):
    john = auth_headers("john@example.com")
    john_task = make_task(john)

    params = {
        "mode": "classic",
        "start_minutes": 25,
        "break_minutes": 5,
        "num_of_rounds": 2,
    }

    tasks = [
        {
            "task_id": john_task["id"],
            "estimate_minutes": 25,
        }
    ]

    create_session_request = client.post(
        "/sessions", json={"params": params, "tasks": tasks}, headers=john
    )

    john_session = create_session_request.json()
    john_session_task_id = john_session["session_tasks"][0]["id"]

    mark_task_request = client.patch(
        f"/sessions/{john_session['id']}/tasks/{john_session_task_id}",
        json={"completed": True},
        headers=john,
    )

    assert mark_task_request.status_code == 200

    start_time_entry_request = client.post(
        f"/sessions/{john_session['id']}/tasks/{john_session_task_id}/start",
        headers=john,
    )

    assert start_time_entry_request.status_code == 409
