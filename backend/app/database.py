from datetime import timedelta
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import Base, Room, Task
from . import guest_requests


def postgres_url(value: str):
    url = make_url(value)
    if url.get_backend_name() != "postgresql":
        raise ValueError("A PostgreSQL connection URL is required.")
    return url.set(drivername="postgresql+psycopg")


def application_engine():
    value = os.environ.get("DATABASE_URL")
    if not value:
        raise RuntimeError("DATABASE_URL is required.")
    return create_engine(postgres_url(value), pool_pre_ping=True)


def initialize_database(engine):
    Base.metadata.create_all(engine)
    # create_all does not add columns to existing Phase 1/2 tables.
    # Qualify the table explicitly, including isolated test schemas.
    with engine.begin() as connection:
        schema = connection.get_execution_options().get("schema_translate_map", {}).get(None)
        quote = connection.dialect.identifier_preparer.quote
        room_table = (quote(schema) + "." if schema else "") + quote("rooms")
        connection.execute(text(
            f"ALTER TABLE {room_table} ADD COLUMN IF NOT EXISTS latest_booking_at TIMESTAMPTZ"
        ))
        connection.execute(text(
            f"ALTER TABLE {room_table} ADD COLUMN IF NOT EXISTS expected_arrival_date DATE"
        ))
        table = (quote(schema) + "." if schema else "") + quote("tasks")
        connection.execute(text(
            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS kind VARCHAR(20) "
            "NOT NULL DEFAULT 'request'"
        ))
        connection.execute(text(
            f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS cleaner VARCHAR(40)"
        ))
        for index in Task.__table__.indexes:
            index.create(connection, checkfirst=True)
    today = guest_requests.hotel_today()
    # Fictional dates apply only to missing demo rooms, never overwrite stored dates.
    arrivals = {101: today + timedelta(days=1), 108: today}
    rooms = [
        {"number": number, "status": (
            "occupied" if number <= 104 else "dirty" if number <= 107 else "ready"
        ), "expected_arrival_date": arrivals.get(number)}
        for number in range(101, 111)
    ]
    with Session(engine) as session, session.begin():
        session.execute(insert(Room).values(rooms).on_conflict_do_nothing(
            index_elements=[Room.number]
        ))
