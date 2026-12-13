"""Apply one validated delivery per transaction, with PostgreSQL serialization."""
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .booking_input import BookingInput
from .cleaning import apply_checkout
from .models import BookingEvent, Room


def apply_event(engine, event: BookingInput) -> str:
    with Session(engine) as session, session.begin():
        # All staff actions lock this same room first. Read the timestamp only
        # after acquiring the lock; the transaction keeps it until commit.
        room = session.scalar(select(Room).where(
            Room.number == int(event.room)
        ).with_for_update())
        if room is None:
            raise ValueError(f"Room {event.room} was not found")

        latest = room.latest_booking_at
        if latest is not None and event.occurred_at < latest:
            outcome = "stale"
        elif latest is not None and event.occurred_at == latest:
            outcome = "ignored"
        else:
            outcome = "applied"

        # A global primary key arbitrates duplicates even across different rooms.
        # ON CONFLICT waits for an overlapping delivery to commit or roll back.
        # No room/task changes happen unless this transaction owns the new ID.
        recorded = session.scalar(insert(BookingEvent).values(
            event_id=event.event_id, type=event.type, room_number=room.number,
            occurred_at=event.occurred_at, outcome=outcome,
        ).on_conflict_do_nothing(index_elements=[BookingEvent.event_id])
          .returning(BookingEvent.event_id))
        if recorded is None:
            return "duplicate"

        if outcome == "applied":
            if event.type == "checkout":
                apply_checkout(session, room)
            else:
                # Booking confirms occupancy, never completion of cleaning.
                room.status = "occupied"
            room.latest_booking_at = event.occurred_at
        # Context exit commits the outcome, timestamp, room and task together.
        return outcome
