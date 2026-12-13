"""Staff discovery through the API with real isolated PostgreSQL, controlled Gemini."""
from datetime import datetime, timezone
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import guest_requests
from app.main import create_app, get_session
from app.models import GuestRequest, Note, Task


def task_item():
    return dict(kind="task", description="Bring towels", quantity=None, timing=None, applies_today=False)


@pytest.mark.parametrize("path,message", [
    ("unclear", "  Can you bring the usual?\n"),
    ("mixed", "Bring towels and the usual"),
    ("timeout", "Extra towels"),
    ("http", "Extra towels"),
    ("unreadable", "Extra towels"),
    ("invalid", "Extra towels"),
])
def test_failure_paths_discoverable_after_restart(client, engine, monkeypatch, path, message):
    # PRD 5.1–5.3, 5.extra1; mixed certainty must create no partial tasks.
    calls = []
    def generate(text):
        calls.append(text)
        if path == "timeout":
            raise httpx.ReadTimeout("private provider detail")
        if path == "http":
            raise httpx.HTTPStatusError("private provider detail", request=httpx.Request("POST", "https://example.test"), response=httpx.Response(503))
        if path == "unreadable":
            return "unreadable"
        if path == "invalid":
            return json.dumps({"target_rooms": [], "certain": True, "items": [{"kind": "task"}]})
        return json.dumps({"target_rooms": [], "certain": False, "items": [task_item()] if path == "mixed" else []})
    monkeypatch.setattr(guest_requests, "call_gemini", generate)
    result = client.post("/guest-requests", json={"room_number": 103, "message": message})
    assert result.status_code == 201
    assert result.json()["message"] == "Message received. Fulfilment is not guaranteed."
    expected = [{"id": result.json()["id"], "room_number": 103, "message": message, "status": "review"}]
    for _ in range(2):
        with TestClient(create_app(engine)) as reopened:
            response = reopened.get("/guest-requests/review")
            assert response.status_code == 200
            assert response.json() == expected
            assert reopened.get("/tasks").json() == []
            assert reopened.get("/rooms/103/notes").json()["notes"] == []
            assert reopened.get("/rooms/103").json()["status"] == "occupied"
    assert calls == [message]  # Discovery never makes another model call.


def test_interrupted_processing_visible_while_model_pending_and_after_restart(client, engine, monkeypatch):
    # PRD 5.extra2: interrupt after the original is committed, before item writes.
    class Interrupted(Exception):
        pass
    def interrupt(message):
        records = client.get("/guest-requests/review").json()
        assert len(records) == 1
        assert records[0]["status"] == "processing"
        assert records[0]["message"] == message
        raise Interrupted()
    monkeypatch.setattr(guest_requests, "call_gemini", interrupt)
    with pytest.raises(Interrupted):
        client.post("/guest-requests", json={"room_number": 101, "message": "Original before interruption"})
    with TestClient(create_app(engine)) as reopened:
        records = reopened.get("/guest-requests/review").json()
        assert records == [{"id": records[0]["id"], "room_number": 101,
                            "message": "Original before interruption", "status": "processing"}]
        assert reopened.get("/tasks").json() == []


def test_item_write_failure_remains_discoverable_without_partial_items(client, engine, monkeypatch):
    monkeypatch.setattr(guest_requests, "call_gemini", lambda message: json.dumps({
        "target_rooms": [], "certain": True, "items": [task_item(), dict(task_item(), kind="note")],
    }))
    def fail(mapper, connection, target):
        raise OperationalError("hidden", {}, Exception("private"))
    event.listen(Note, "before_insert", fail)
    try:
        receipt = client.post("/guest-requests", json={"room_number": 103, "message": "Towels and preference"})
    finally:
        event.remove(Note, "before_insert", fail)
    assert receipt.status_code == 201
    with TestClient(create_app(engine)) as reopened:
        records = reopened.get("/guest-requests/review").json()
        assert records == [{"id": receipt.json()["id"], "room_number": 103,
                            "message": "Towels and preference", "status": "processing"}]
    with Session(engine) as session:
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []


def test_review_empty_ordering_filtering_and_no_writes(client, engine, monkeypatch):
    assert client.get("/guest-requests/review").json() == []
    def unexpected(message):
        pytest.fail("Review reads must not call Gemini")
    monkeypatch.setattr(guest_requests, "call_gemini", unexpected)
    with Session(engine) as session, session.begin():
        originals = [GuestRequest(room_number=room, message=message, status=status,
                     local_date=guest_requests.hotel_today(), timezone="Asia/Kolkata",
                     created_at=datetime.now(timezone.utc)) for room, message, status in [
                         (103, "First", "review"), (101, "Confirmed", "processed"),
                         (101, "  <script>alert(1)</script>\nFull message  ", "processing")]]
        session.add_all(originals)
        session.flush()
        expected = [{"id": original.id, "room_number": original.room_number,
                     "message": original.message, "status": original.status}
                    for original in originals if original.status != "processed"]
    for _ in range(2):
        assert client.get("/guest-requests/review").json() == expected
    with Session(engine) as session:
        assert [r.status for r in session.scalars(select(GuestRequest).order_by(GuestRequest.id))] == ["review", "processed", "processing"]


def test_review_database_failure_is_safe_and_distinct_from_empty(client):
    def unavailable():
        raise OperationalError("hidden SQL", {}, Exception("private credentials"))
        yield
    client.app.dependency_overrides[get_session] = unavailable
    try:
        result = client.get("/guest-requests/review")
        assert result.status_code == 503
        assert result.json() == {"detail": "Database unavailable. Please retry."}
    finally:
        client.app.dependency_overrides.clear()
