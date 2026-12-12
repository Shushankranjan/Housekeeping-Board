from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, text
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
