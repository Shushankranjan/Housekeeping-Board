"""Cleaning changes shared by staff actions and booking imports.

Callers must hold the room row lock and own the transaction.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Room, Task


def cleaning_task(session: Session, number: int):
    task = session.scalar(select(Task).where(
        Task.room_number == number, Task.kind == "cleaning", Task.status == "pending"
    ))
    if task is None:
        task = Task(room_number=number, description="Clean room", kind="cleaning")
        session.add(task)
    return task


def apply_checkout(session: Session, room: Room):
    cleaning_task(session, room.number)
    room.status = "dirty"
