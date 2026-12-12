import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.main import create_app, get_session
from app.models import Room, Task


def test_initial_rooms_and_detail(client):
    # PRD 1.1, 1.2
    response = client.get("/rooms")
    assert response.status_code == 200
    rooms = response.json()
    assert [room["number"] for room in rooms] == list(range(101, 111))
    assert [room["status"] for room in rooms] == ["occupied"] * 4 + ["dirty"] * 3 + ["ready"] * 3
    detail = client.get("/rooms/101")
    assert detail.status_code == 200
    assert detail.json() == rooms[0]


def test_unknown_room_does_not_change_rooms(client):
    # PRD 1.3
    before = client.get("/rooms").json()
    response = client.get("/rooms/999")
    assert response.status_code == 404
    assert "999" in response.json()["detail"]
    assert client.get("/rooms").json() == before


def test_create_list_and_read_task(client):
    # PRD 1.extra1
    assert client.get("/tasks").json() == []
    response = client.post("/tasks", json={"room_number": 101, "description": "Bring extra towels"})
    assert response.status_code == 201
    task = response.json()
    assert isinstance(task["id"], int)
    assert task == {"id": task["id"], "room_number": 101,
                    "description": "Bring extra towels", "status": "pending",
                    "kind": "request", "cleaner": None}
    assert client.get("/tasks").json() == [task]
    assert client.get(f"/tasks/{task['id']}").json() == task


@pytest.mark.parametrize("body,status", [
    ({"room_number": 101, "description": ""}, 422),
    ({"room_number": 101, "description": " \t\n "}, 422),
    ({"room_number": 999, "description": "Towels"}, 404),
    ({"room_number": 101}, 422),
    ({"room_number": "101", "description": "Towels"}, 422),
    ({"room_number": 101, "description": "Towels", "status": "completed"}, 422),
])
def test_invalid_task_is_atomic(client, body, status):
    # PRD 1.extra2 and input validation
    before = client.get("/tasks").json()
    response = client.post("/tasks", json=body)
    assert response.status_code == status
    assert response.json()["detail"]
    if status == 404:
        assert "999" in response.json()["detail"]
    assert client.get("/tasks").json() == before


def test_missing_task(client):
    response = client.get("/tasks/999")
    assert response.status_code == 404
    assert "999" in response.json()["detail"]


def test_restart_preserves_edits_tasks_and_inserts_missing_rooms(engine):
    # PRD 1.extra3: independent application lifespans against the same database.
    with TestClient(create_app(engine)) as first:
        task = first.post("/tasks", json={"room_number": 101, "description": "Towels"}).json()
        with Session(engine) as session, session.begin():
            session.get(Room, 101).status = "ready"
            session.delete(session.get(Room, 110))
    for _ in range(2):
        with TestClient(create_app(engine)) as restarted:
            rooms = restarted.get("/rooms").json()
            assert len(rooms) == 10
            assert len({room["number"] for room in rooms}) == 10
            assert restarted.get("/rooms/101").json()["status"] == "ready"
            assert restarted.get("/rooms/110").json()["status"] == "ready"
            assert restarted.get("/tasks").json() == [task]


@pytest.mark.parametrize("path", ["/rooms", "/tasks"])
def test_database_failure_is_not_empty_list(client, path):
    def unavailable():
        raise OperationalError("hidden SQL", {}, Exception("private credentials"))
        yield  # dependency remains a generator
    client.app.dependency_overrides[get_session] = unavailable
    try:
        response = client.get(path)
        assert response.status_code == 503
        assert response.json() == {"detail": "Database unavailable. Please retry."}
        assert "private" not in response.text
    finally:
        client.app.dependency_overrides.clear()


@pytest.mark.parametrize("record", [
    lambda: Room(number=101, status="ready"),
    lambda: Room(number=999, status="invalid"),
    lambda: Task(room_number=999, description="Towels"),
    lambda: Task(room_number=101, description=" "),
    lambda: Task(room_number=101, description="Towels", status="invalid"),
])
def test_database_constraints(client, engine, record):
    with Session(engine) as session:
        with pytest.raises(IntegrityError):
            with session.begin():
                session.add(record())
                session.flush()
        assert session.scalar(select(Room).where(Room.number == 101)) is not None
        assert session.scalars(select(Task)).all() == []
