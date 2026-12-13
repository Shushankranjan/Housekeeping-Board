"""Phase B: real isolated PostgreSQL; only the hotel clock is controlled."""
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, MetaData, String, Table
from sqlalchemy.orm import Session

from app import guest_requests
from app.database import initialize_database
from app.main import create_app
from app.models import Room


def test_hotel_date_rolls_over_at_kolkata_midnight(client, monkeypatch):
    monkeypatch.setenv("HOTEL_TIMEZONE", "Asia/Kolkata")

    class Clock:
        instant = datetime(2026, 12, 13, 18, 29, tzinfo=timezone.utc)

        @classmethod
        def now(cls, zone):
            return cls.instant.astimezone(zone)

    monkeypatch.setattr(guest_requests, "datetime", Clock)
    response = client.get("/hotel-date")
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "local_date": "2026-12-13", "timezone": "Asia/Kolkata",
    }
    Clock.instant = datetime(2026, 12, 13, 18, 30, tzinfo=timezone.utc)
    assert client.get("/hotel-date").json()["local_date"] == "2026-12-14"
    assert guest_requests.hotel_today() == date(2026, 12, 14)


def test_arrivals_restart_and_date_reload_preserve_room_work(engine, monkeypatch):
    # B.1/B.extra1 data contract; rendered ordering is covered by PhaseB.test.tsx.
    today = date(2026, 12, 13)
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: today)
    with TestClient(create_app(engine)) as client:
        with Session(engine) as session, session.begin():
            for number, arrival in [(108, today), (101, today + timedelta(days=1)), (104, None)]:
                room = session.get(Room, number)
                room.status = "dirty"
                room.expected_arrival_date = arrival
        assigned = client.put("/rooms/108/cleaner", json={"cleaner": "Ben"})
        assert assigned.status_code == 200
        assert client.post("/tasks", json={"room_number": 104, "description": "Bring towels"}).status_code == 201
        before_rooms = client.get("/rooms").json()
        before_tasks = client.get("/tasks").json()
        assert client.get("/rooms/108").json()["expected_arrival_date"] == today.isoformat()
        assert client.get("/rooms/104").json()["expected_arrival_date"] is None
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: today + timedelta(days=1))
    for _ in range(2):
        with TestClient(create_app(engine)) as reloaded:
            assert reloaded.get("/hotel-date").json()["local_date"] == "2026-12-14"
            assert reloaded.get("/rooms").json() == before_rooms
            assert reloaded.get("/tasks").json() == before_tasks


def test_additive_upgrade_preserves_existing_rooms_and_seed_dates(engine, monkeypatch):
    # A legacy rooms table has no arrival column. Existing rooms remain undated.
    old = MetaData()
    rooms = Table("rooms", old, Column("number", Integer, primary_key=True),
                  Column("status", String(20), nullable=False))
    old.create_all(engine)
    with engine.begin() as connection:
        connection.execute(rooms.insert(), [{"number": 104, "status": "dirty"}])
    today = date(2026, 12, 13)
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: today)
    initialize_database(engine)
    with Session(engine) as session:
        assert session.get(Room, 104).status == "dirty"
        assert session.get(Room, 104).expected_arrival_date is None
        assert session.get(Room, 108).expected_arrival_date == today
        assert session.get(Room, 101).expected_arrival_date == today + timedelta(days=1)
    monkeypatch.setattr(guest_requests, "hotel_today", lambda: today + timedelta(days=7))
    initialize_database(engine)
    with Session(engine) as session:
        assert session.get(Room, 108).expected_arrival_date == today
        assert session.get(Room, 101).expected_arrival_date == today + timedelta(days=1)
        assert session.get(Room, 104).expected_arrival_date is None
