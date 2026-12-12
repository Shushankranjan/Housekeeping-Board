import os

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import Base, Room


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
    rooms = [
        {"number": number, "status": (
            "occupied" if number <= 104 else "dirty" if number <= 107 else "ready"
        )}
        for number in range(101, 111)
    ]
    with Session(engine) as session, session.begin():
        session.execute(insert(Room).values(rooms).on_conflict_do_nothing(
            index_elements=[Room.number]
        ))
