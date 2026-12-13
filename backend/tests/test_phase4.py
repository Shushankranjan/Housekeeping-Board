"""PostgreSQL integration with controlled Gemini output; no real Gemini calls."""
from datetime import date
import json

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app import guest_requests
from app.main import create_app
from app.models import GuestRequest, Note, Room, Task


def item(kind="task", description="Bring extra towels", **changes):
    return dict(kind=kind, description=description, quantity=None, timing=None,
                applies_today=False) | changes


def stub(monkeypatch, result):
    calls = []
    def generate(message):
        calls.append(message)
        return json.dumps(result)
    monkeypatch.setattr(guest_requests, "call_gemini", generate)
    return calls


def submit(client, message="Extra towels", room=103):
    return client.post("/guest-requests", json={"room_number": room, "message": message})


@pytest.fixture(autouse=True)
def demo_timezone(monkeypatch):
    monkeypatch.setenv("HOTEL_TIMEZONE", "Asia/Kolkata")


def test_mixed_request_persistence_and_room_isolation(client, engine, monkeypatch):
    # PRD 4.1–4.3: model controlled here; real-model acceptance is manual.
    message = "  Can I have extra towels, and please skip cleaning today.  "
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: date(2026, 12, 12))
    note = item("note", "Skip cleaning", timing="today", applies_today=True)
    calls = stub(monkeypatch, {"target_rooms": [], "certain": True, "items": [item(), note]})
    # Confirm the original is already visible through another DB connection.
    generate = guest_requests.call_gemini
    def check_saved(text):
        with Session(engine) as session:
            original = session.scalar(select(GuestRequest))
            assert original.message == message
            assert original.room_number == 103
            assert original.status == "processing"
            assert original.local_date == date(2026, 12, 12)
        return generate(text)
    monkeypatch.setattr(guest_requests, "call_gemini", check_saved)
    receipt = submit(client, message)
    assert receipt.status_code == 201
    assert receipt.json()["room_number"] == 103
    assert calls == [message]
    for _ in range(2):
        with TestClient(create_app(engine)) as reopened:
            tasks = reopened.get("/tasks").json()
            assert len(tasks) == 1
            assert tasks[0]["room_number"] == 103
            assert tasks[0]["status"] == "pending"
            assert tasks[0]["kind"] == "request"
            assert tasks[0]["description"] == "Bring extra towels"
            notes = reopened.get("/rooms/103/notes").json()
            assert notes["notes"][0]["applies_on"] == "2026-12-12"
            assert "Skip cleaning" in notes["notes"][0]["description"]
            assert notes["timezone"] == "Asia/Kolkata"
            assert reopened.get("/rooms/101/notes").json()["notes"] == []
            assert reopened.get("/rooms/103").json()["status"] == "occupied"
    with Session(engine) as session:
        assert session.scalar(select(GuestRequest)).status == "processed"


@pytest.mark.parametrize("message,room,status", [("", 103, 422), (" \n", 103, 422), ("Towels", 999, 404)])
def test_invalid_input_never_calls_model(client, engine, monkeypatch, message, room, status):
    # PRD 4.extra1
    calls = stub(monkeypatch, {})
    assert submit(client, message, room).status_code == status
    assert not calls
    with Session(engine) as session:
        assert session.scalars(select(GuestRequest)).all() == []
        assert session.scalars(select(Task)).all() == []


@pytest.mark.parametrize("room,status", [(105, "dirty"), (108, "ready")])
def test_unoccupied_room_rejects_request_without_writes_or_model_call(client, engine, monkeypatch, room, status):
    calls = stub(monkeypatch, {})
    response = submit(client, room=room)
    assert response.status_code == 409
    assert response.json() == {
        "detail": f"Room {room} must be occupied for this action; it is {status}."
    }
    assert calls == []
    with Session(engine) as session:
        assert session.get(Room, room).status == status
        for model in (GuestRequest, Task, Note):
            assert session.scalars(select(model)).all() == []


def test_request_rejected_after_checkout_and_after_cleaning(client, engine, monkeypatch):
    calls = stub(monkeypatch, {})
    assert client.post("/rooms/103/checkout").status_code == 200
    with Session(engine) as session:
        cleaning_id = session.scalar(select(Task)).id
    for status in ("dirty", "ready"):
        assert submit(client).status_code == 409
        assert client.get("/rooms/103").json()["status"] == status
        with Session(engine) as session:
            assert session.scalars(select(GuestRequest)).all() == []
            assert session.scalars(select(Note)).all() == []
            assert [task.id for task in session.scalars(select(Task))] == [cleaning_id]
        if status == "dirty":
            assert client.post("/rooms/103/clean").status_code == 200
    assert calls == []


@pytest.mark.parametrize("raw", [
    '{"target_rooms": [], "certain":true,"items":[{"kind":"task","description":"Towels","quantity":null,"timing":null,"applies_today":false,"room_number":101}]}',
    '{"target_rooms": [], "certain":false,"items":[{"kind":"task","description":"Towels","quantity":null,"timing":null,"applies_today":false}]}',
    '{"target_rooms": [], "certain":true,"items":[]}',
    'unreadable',
    '{"target_rooms": [], "certain":true,"items":[{"kind":"task","description":"Towels","quantity":"2","timing":null,"applies_today":false}]}',
    '{"target_rooms": [], "certain":true,"items":[{"kind":"task","description":"Towels","quantity":null,"timing":"tomorrow","applies_today":false}]}',
])
def test_invalid_or_uncertain_output_preserves_original_without_items(client, engine, monkeypatch, raw):
    # Includes 4.extra2: a model-supplied room is rejected, never used.
    monkeypatch.setattr(guest_requests, "call_gemini", lambda message: raw)
    assert submit(client).status_code == 201
    with Session(engine) as session:
        original = session.scalar(select(GuestRequest))
        assert original.message == "Extra towels"
        assert original.room_number == 103
        assert original.status == "review"
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []


@pytest.mark.parametrize("error", [httpx.ReadTimeout("secret"), httpx.HTTPStatusError(
    "secret", request=httpx.Request("POST", "https://example.test"), response=httpx.Response(429)), ValueError("secret")])
def test_provider_failure_returns_safe_receipt_and_preserves_original(client, engine, monkeypatch, error):
    def fail(message):
        raise error
    monkeypatch.setattr(guest_requests, "call_gemini", fail)
    result = submit(client)
    assert result.status_code == 201
    assert "secret" not in result.text
    with Session(engine) as session:
        assert session.scalar(select(GuestRequest)).status == "review"
        assert session.scalars(select(Task)).all() == []


@pytest.mark.parametrize("case,reason", [
    ("configuration", "missing_or_invalid_configuration"),
    ("connect_timeout", "provider_connect_timeout"),
    ("read_timeout", "provider_read_timeout"),
    ("connection", "provider_connection_error"),
    ("other_http", "provider_http_error"),
    ("http", "provider_http_status_429"),
    ("invalid", "response_validation_failure"),
    ("unclear", "unclear_or_empty_interpretation"),
    ("empty", "unclear_or_empty_interpretation"),
])
def test_review_warning_is_categorized_and_contains_no_sensitive_data(
        client, engine, monkeypatch, caplog, case, reason):
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "private-key")
    message = "private guest message"
    if case == "configuration":
        monkeypatch.delenv("GEMINI_API_KEY")
    elif case == "unclear":
        stub(monkeypatch, {"target_rooms": [], "certain": False, "items": []})
    elif case == "empty":
        stub(monkeypatch, {"target_rooms": [], "certain": True, "items": []})
    else:
        errors = {
            "connect_timeout": httpx.ConnectTimeout("private-key private guest message"),
            "read_timeout": httpx.ReadTimeout("private-key private guest message"),
            "connection": httpx.ConnectError("private-key private guest message"),
            "other_http": httpx.WriteTimeout("private-key private guest message"),
            "http": httpx.HTTPStatusError(
                "private-key private guest message", request=httpx.Request("POST", "https://example.test"),
                response=httpx.Response(429, text="private provider response")),
        }
        def generate(_message):
            if case == "invalid":
                return "private provider response"
            raise errors[case]
        monkeypatch.setattr(guest_requests, "call_gemini", generate)

    with caplog.at_level("WARNING", logger="app.guest_requests"):
        receipt = submit(client, message)
    assert receipt.status_code == 201
    request_id = receipt.json()["id"]
    records = [record for record in caplog.records if record.name == "app.guest_requests"]
    assert len(records) == 1
    assert records[0].getMessage() == (
        f"Guest request sent to review: request_id={request_id} model=test-model reason={reason}"
    )
    assert records[0].exc_info is None
    assert all(value not in caplog.text for value in
               ("private-key", message, "private provider response"))
    with Session(engine) as session:
        assert session.get(GuestRequest, request_id).status == "review"
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []


def test_review_warning_redacts_invalid_model_configuration(client, monkeypatch, caplog):
    monkeypatch.setenv("GEMINI_API_KEY", "private-key")
    monkeypatch.setenv("GEMINI_MODEL", "private-key\nprivate guest message")
    with caplog.at_level("WARNING", logger="app.guest_requests"):
        receipt = submit(client, "private guest message")
    assert receipt.status_code == 201
    assert "model=<missing or invalid> reason=missing_or_invalid_configuration" in caplog.text
    assert "private-key" not in caplog.text
    assert "private guest message" not in caplog.text


def test_atomic_items_and_saved_original_after_write_failure(client, engine, monkeypatch):
    stub(monkeypatch, {"target_rooms": [], "certain": True, "items": [item(), item("note", "Skip cleaning")]})
    def fail(mapper, connection, target):
        raise OperationalError("hidden", {}, Exception("secret"))
    event.listen(Note, "before_insert", fail)
    try:
        assert submit(client).status_code == 201
    finally:
        event.remove(Note, "before_insert", fail)
    with Session(engine) as session:
        assert session.scalar(select(GuestRequest)).status == "processing"
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []


def test_note_expires_on_next_hotel_date(client, engine, monkeypatch):
    # PRD 4.extra3
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: date(2026, 12, 12))
    stub(monkeypatch, {"target_rooms": [], "certain": True, "items": [item("note", "Skip cleaning", timing="today", applies_today=True)]})
    assert submit(client, "Skip cleaning today").status_code == 201
    assert len(client.get("/rooms/103/notes").json()["notes"]) == 1
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: date(2026, 12, 13))
    assert client.get("/rooms/103/notes").json()["notes"] == []
    with Session(engine) as session:
        assert session.scalar(select(Note)).applies_on == date(2026, 12, 12)


def test_explicit_quantity_and_timing_kept_in_task(client, monkeypatch):
    stub(monkeypatch, {"target_rooms": [], "certain": True, "items": [item(quantity="two", timing="at 6pm")]})
    assert submit(client, "Bring two extra towels at 6pm").status_code == 201
    assert client.get("/tasks").json()[0]["description"] == "Bring extra towels\nQuantity: two; Timing: at 6pm"


def test_local_date_uses_configured_timezone(monkeypatch):
    from datetime import datetime, timezone
    class FixedDateTime:
        @staticmethod
        def now(zone):
            return datetime(2026, 12, 12, 20, tzinfo=timezone.utc).astimezone(zone)
    monkeypatch.setattr(guest_requests, "datetime", FixedDateTime)
    monkeypatch.setenv("HOTEL_TIMEZONE", "Asia/Kolkata")
    assert guest_requests.hotel_today() == date(2026, 12, 13)
    monkeypatch.setenv("HOTEL_TIMEZONE", "UTC")
    assert guest_requests.hotel_today() == date(2026, 12, 12)


def test_gemini_http_contract(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    def handle(request):
        assert request.url.path.endswith("/test-model:generateContent")
        assert "test-secret" not in str(request.url)
        assert request.headers["x-goog-api-key"] == "test-secret"
        body = json.loads(request.content)
        assert body["generationConfig"]["responseMimeType"] == "application/json"
        assert body["generationConfig"]["responseJsonSchema"]["additionalProperties"] is False
        return httpx.Response(200, json={"candidates": [{"finishReason": "STOP", "content": {
            "parts": [{"text": '{"target_rooms": [], "certain":true,"items":[]}'}]}}]})
    real_client = httpx.Client
    def test_client(**kwargs):
        timeout = kwargs["timeout"]
        assert (timeout.connect, timeout.read, timeout.write, timeout.pool) == (5.0, 45.0, 30.0, 30.0)
        return real_client(transport=httpx.MockTransport(handle), **kwargs)
    monkeypatch.setattr(guest_requests.httpx, "Client", test_client)
    assert guest_requests.call_gemini("Towels") == '{"target_rooms": [], "certain":true,"items":[]}'


def test_original_save_failure_does_not_call_gemini(client, engine, monkeypatch):
    calls = stub(monkeypatch, {})
    def fail(mapper, connection, target):
        raise OperationalError("hidden", {}, Exception("secret"))
    event.listen(GuestRequest, "before_insert", fail)
    try:
        assert submit(client).status_code == 503
    finally:
        event.remove(GuestRequest, "before_insert", fail)
    assert calls == []
    with Session(engine) as session:
        assert session.scalars(select(GuestRequest)).all() == []


def test_one_invalid_item_prevents_all_writes(client, engine, monkeypatch):
    stub(monkeypatch, {"target_rooms": [], "certain": True, "items": [item(), {"kind": "note"}]})
    assert submit(client).status_code == 201
    with Session(engine) as session:
        assert session.scalar(select(GuestRequest)).status == "review"
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []


def target(room, evidence):
    return {"room_number": room, "evidence": evidence}


@pytest.mark.parametrize("room,message,targets", [
    (101, "Bring towels to room 102", [target(102, "to room 102")]),
    (101, "Towels for room 101 and water for room 102",
     [target(101, "for room 101"), target(102, "for room 102")]),
    (101, "Water for room 102 and skip cleaning in room 101 today",
     [target(102, "for room 102"), target(101, "in room 101")]),
    (101, "Bring water to rooms 101 and 102",
     [target(101, "to rooms 101 and 102"), target(102, "to rooms 101 and 102")]),
    (101, "Bring water to room 101 and 102",
     [target(101, "to room 101 and 102"), target(102, "to room 101 and 102")]),
    (101, "Bring water to rooms 101, 102 and 103",
     [target(101, "rooms 101, 102 and 103"), target(102, "rooms 101, 102 and 103"),
      target(103, "rooms 101, 102 and 103")]),
    (101, "Bring towels to Room #102", [target(102, "to Room #102")]),
    (101, "Bring towels to ROOM NUMBER 102", [target(102, "to ROOM NUMBER 102")]),
    (101, "Bring towels to room 999", [target(999, "to room 999")]),
    (103, "Bring towels to room 101", [target(101, "to room 101")]),
    (101, "send 3 bottles to 107", [target(107, "to 107")]),
    (101, "Please deliver water for 107", [target(107, "for 107")]),
    (101, "Send 3 bottles to 101 and towels to 107",
     [target(101, "to 101"), target(107, "to 107")]),
    (101, "Send towels to one hundred and seven",
     [target(107, "to one hundred and seven")]),
])
def test_conflicting_room_rejects_entire_submission(client, engine, monkeypatch, room, message, targets):
    # Controlled semantic extraction, not a claim about live Gemini accuracy.
    # Additional 4.3 / 4.extra2 regression: no partial tasks or notes are saved.
    stub(monkeypatch, {"target_rooms": [], "certain": True,
                       "items": [item(), item("note", "Skip cleaning")]})
    assert submit(client, "Extra towels", room).status_code == 201
    with Session(engine) as session:
        before = {
            model: [record.id for record in session.scalars(select(model).order_by(model.id))]
            for model in (GuestRequest, Task, Note)
        }
    calls = stub(monkeypatch, {"target_rooms": targets, "certain": True,
                               "items": [item(), item("note", "Skip cleaning")]})
    response = submit(client, message, room)
    assert response.status_code == 422
    assert response.json() == {"detail": f"Requests can only be made for Room {room}"}
    assert "id" not in response.json()
    assert calls == [message]
    assert client.get("/guest-requests/review").json() == []
    with Session(engine) as session:
        for model, ids in before.items():
            assert [record.id for record in session.scalars(select(model).order_by(model.id))] == ids


@pytest.mark.parametrize("room,message,quantity,targets", [
    (101, "Bring two bottles", "two", []),
    (101, "Bring 2 bottles", "2", []),
    (101, "Bring two bottles to room 101", "two", [target(101, "to room 101")]),
    (101, "Bring towels to room 101 and 2 bottles", "2", [target(101, "to room 101")]),
    (101, "Bring towels to room 101 and two bottles", "two", [target(101, "to room 101")]),
    (101, "Room 101: bring two bottles and skip cleaning today", "two", [target(101, "Room 101")]),
    (103, "Bring two bottles to room 103", "two", [target(103, "to room 103")]),
    (101, "send 3 bottles to 101", "3", [target(101, "to 101")]),
    (107, "send 3 bottles to 107", "3", [target(107, "to 107")]),
    (101, "Bring 107 bottles", "107", []),
    (101, "Bring two bottles; room 107 recommended this water", "two", []),
])
def test_selected_or_omitted_room_and_bottle_quantities_are_allowed(client, engine, monkeypatch, room, message, quantity, targets):
    # This test covers interpretation for an occupied room, including seeded 107.
    with Session(engine) as session, session.begin():
        session.get(Room, room).status = "occupied"
    calls = stub(monkeypatch, {"target_rooms": targets, "certain": True, "items": [
        item(description="Bring bottles", quantity=quantity),
    ]})
    response = submit(client, message, room)
    assert response.status_code == 201
    assert response.json()["room_number"] == room
    assert calls == [message]
    with Session(engine) as session:
        original = session.scalar(select(GuestRequest))
        assert original.message == message
        assert original.room_number == room
        assert original.status == "processed"
        task = session.scalar(select(Task))
        assert task.room_number == room
        assert task.description == f"Bring bottles\nQuantity: {quantity}"


@pytest.mark.parametrize("result", [
    {"certain": True, "items": [item()]},  # Missing destination assessment.
    {"target_rooms": [{"room_number": 107, "evidence": "not in the message"}],
     "certain": True, "items": [item()]},
    {"target_rooms": [{"room_number": "107", "evidence": "to 107"}],
     "certain": True, "items": [item()]},
])
def test_invalid_room_assessment_goes_to_review_without_items(client, engine, monkeypatch, result):
    stub(monkeypatch, result)
    assert submit(client, "send 3 bottles to 107", 101).status_code == 201
    with Session(engine) as session:
        assert session.scalar(select(GuestRequest)).status == "review"
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []


def test_conflicting_room_rejected_even_when_another_instruction_is_unclear(client, engine, monkeypatch):
    stub(monkeypatch, {"target_rooms": [target(107, "to 107")], "certain": False, "items": []})
    response = submit(client, "send 3 bottles to 107 and bring the usual", 101)
    assert response.status_code == 422
    assert response.json() == {"detail": "Requests can only be made for Room 101"}
    with Session(engine) as session:
        assert session.scalars(select(GuestRequest)).all() == []
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []
