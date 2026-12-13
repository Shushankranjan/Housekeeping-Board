from datetime import date, datetime

from sqlalchemy import Date, DateTime, CheckConstraint, ForeignKey, Index, Integer, String, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("status IN ('occupied', 'dirty', 'ready')", name="room_status"),
    )

    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    expected_arrival_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    latest_booking_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BookingEvent(Base):
    __tablename__ = "booking_events"
    __table_args__ = (
        CheckConstraint("length(trim(event_id)) > 0", name="booking_event_id"),
        CheckConstraint("type IN ('checkin', 'checkout')", name="booking_event_type"),
        CheckConstraint("outcome IN ('applied', 'stale', 'ignored')", name="booking_event_outcome"),
    )

    event_id: Mapped[str] = mapped_column(Text, primary_key=True)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    room_number: Mapped[int] = mapped_column(ForeignKey("rooms.number"), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    outcome: Mapped[str] = mapped_column(String(20), nullable=False)


class Task(Base):
    __tablename__ = "tasks"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'completed')", name="task_status"),
        CheckConstraint("length(trim(description)) > 0", name="task_description"),
    )

    kind: Mapped[str] = mapped_column(
        String(20), nullable=False, default="request", server_default="request"
    )
    cleaner: Mapped[str | None] = mapped_column(String(40), nullable=True)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_number: Mapped[int] = mapped_column(ForeignKey("rooms.number"), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")


# Enforce at most one pending cleaning task per room, including concurrent writes.
Index(
    "one_active_cleaning_task", Task.room_number, unique=True,
    postgresql_where=text("kind = 'cleaning' AND status = 'pending'"),
)


class GuestRequest(Base):
    __tablename__ = "guest_requests"
    __table_args__ = (CheckConstraint("status IN ('processing', 'processed', 'review')", name="guest_request_status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    room_number: Mapped[int] = mapped_column(ForeignKey("rooms.number"), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    timezone: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="processing")


class Note(Base):
    __tablename__ = "notes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("guest_requests.id"), nullable=False)
    room_number: Mapped[int] = mapped_column(ForeignKey("rooms.number"), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    applies_on: Mapped[date | None] = mapped_column(Date, nullable=True)
