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
from app.models import GuestRequest, Note, Task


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
    calls = stub(monkeypatch, {"certain": True, "items": [item(), note]})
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


@pytest.mark.parametrize("raw", [
    '{"certain":true,"items":[{"kind":"task","description":"Towels","quantity":null,"timing":null,"applies_today":false,"room_number":101}]}',
    '{"certain":false,"items":[{"kind":"task","description":"Towels","quantity":null,"timing":null,"applies_today":false}]}',
    '{"certain":true,"items":[]}',
    'unreadable',
    '{"certain":true,"items":[{"kind":"task","description":"Towels","quantity":"2","timing":null,"applies_today":false}]}',
    '{"certain":true,"items":[{"kind":"task","description":"Towels","quantity":null,"timing":"tomorrow","applies_today":false}]}',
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


def test_atomic_items_and_saved_original_after_write_failure(client, engine, monkeypatch):
    stub(monkeypatch, {"certain": True, "items": [item(), item("note", "Skip cleaning")]})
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
    stub(monkeypatch, {"certain": True, "items": [item("note", "Skip cleaning", timing="today", applies_today=True)]})
    assert submit(client, "Skip cleaning today").status_code == 201
    assert len(client.get("/rooms/103/notes").json()["notes"]) == 1
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: date(2026, 12, 13))
    assert client.get("/rooms/103/notes").json()["notes"] == []
    with Session(engine) as session:
        assert session.scalar(select(Note)).applies_on == date(2026, 12, 12)


def test_explicit_quantity_and_timing_kept_in_task(client, monkeypatch):
    stub(monkeypatch, {"certain": True, "items": [item(quantity="two", timing="at 6pm")]})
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
            "parts": [{"text": '{"certain":true,"items":[]}'}]}}]})
    real_client = httpx.Client
    monkeypatch.setattr(guest_requests.httpx, "Client", lambda **kwargs: real_client(
        transport=httpx.MockTransport(handle), **kwargs))
    assert guest_requests.call_gemini("Towels") == '{"certain":true,"items":[]}'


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
    stub(monkeypatch, {"certain": True, "items": [item(), {"kind": "note"}]})
    assert submit(client).status_code == 201
    with Session(engine) as session:
        assert session.scalar(select(GuestRequest)).status == "review"
        assert session.scalars(select(Task)).all() == []
        assert session.scalars(select(Note)).all() == []
