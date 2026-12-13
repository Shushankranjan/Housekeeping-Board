from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
import os

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .database import application_engine, initialize_database
from .models import GuestRequest, Note, Room, Task
from . import guest_requests
from .schemas import GuestRequestCreate, GuestReceipt, NoteResponse, RoomNotesResponse, ReviewRequestResponse
from .schemas import CLEANERS, CleanerAssignment, RoomResponse, TaskCreate, TaskResponse

logger = logging.getLogger(__name__)


def get_session(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


def create_app(engine=None):
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        owned_engine = engine is None
        app.state.engine = application_engine() if owned_engine else engine
        try:
            guest_requests.hotel_timezone()  # Fail startup for an invalid configured timezone.
            initialize_database(app.state.engine)
            yield
        finally:
            if owned_engine:
                app.state.engine.dispose()

    app = FastAPI(title="Housekeeping API", lifespan=lifespan)
    frontend_origin = os.environ.get("FRONTEND_ORIGIN", "").strip().rstrip("/")
    if frontend_origin:
        if frontend_origin == "*":
            raise ValueError("FRONTEND_ORIGIN must be an exact frontend origin.")
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[frontend_origin],
            allow_methods=["GET", "POST", "PUT"],
            allow_headers=["Content-Type"],
            allow_credentials=False,
        )

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, exc: SQLAlchemyError):
        # Do not expose SQL statements, connection strings or credentials.
        logger.error("Database operation failed (%s)", type(exc).__name__)
        return JSONResponse(status_code=503, content={
            "detail": "Database unavailable. Please retry."
        })

    @app.get("/rooms", response_model=list[RoomResponse])
    def list_rooms(session: Session = Depends(get_session)):
        return session.scalars(select(Room).order_by(Room.number)).all()

    @app.get("/rooms/{number}", response_model=RoomResponse)
    def get_room(number: int, session: Session = Depends(get_session)):
        room = session.get(Room, number)
        if room is None:
            raise HTTPException(404, f"Room {number} was not found.")
        return room

    @app.post("/tasks", response_model=TaskResponse, status_code=201)
    def create_task(body: TaskCreate, session: Session = Depends(get_session)):
        with session.begin():
            if session.get(Room, body.room_number) is None:
                raise HTTPException(404, f"Room {body.room_number} was not found.")
            task = Task(room_number=body.room_number, description=body.description)
            session.add(task)
            session.flush()
            result = TaskResponse.model_validate(task)
        return result

    @app.get("/tasks", response_model=list[TaskResponse])
    def list_tasks(session: Session = Depends(get_session)):
        return session.scalars(select(Task).order_by(Task.id)).all()

    @app.get("/tasks/{id}", response_model=TaskResponse)
    def get_task(id: int, session: Session = Depends(get_session)):
        task = session.get(Task, id)
        if task is None:
            raise HTTPException(404, f"Task {id} was not found.")
        return task

    @app.get("/cleaners", response_model=list[str])
    def list_cleaners():
        return list(CLEANERS)

    @app.post("/rooms/{number}/tasks/{id}/complete", response_model=TaskResponse)
    def complete_task(number: int, id: int, session: Session = Depends(get_session)):
        with session.begin():
            # Use the same room-first locking order as checkout and cleaning.
            room = session.scalar(select(Room).where(Room.number == number).with_for_update())
            if room is None:
                raise HTTPException(404, f"Room {number} was not found.")
            task = session.scalar(select(Task).where(
                Task.id == id, Task.room_number == number,
            ).with_for_update())
            if task is None:
                raise HTTPException(404, f"Task {id} was not found for room {number}.")
            if room.status == "ready":
                raise HTTPException(409, "Tasks cannot be completed in a ready room.")
            if task.kind != "request":
                raise HTTPException(409, "Use Mark room cleaned to complete a cleaning task.")
            if task.status != "pending":
                raise HTTPException(409, f"Task {id} is already completed.")
            task.status = "completed"
            session.flush()
            result = TaskResponse.model_validate(task)
        return result

    def locked_room(session: Session, number: int, expected: str):
        room = session.scalar(select(Room).where(Room.number == number).with_for_update())
        if room is None:
            raise HTTPException(404, f"Room {number} was not found.")
        if room.status != expected:
            raise HTTPException(
                409, f"Room {number} must be {expected} for this action; it is {room.status}."
            )
        return room

    def cleaning_task(session: Session, number: int):
        # Call only after locking the room, so concurrent actions serialize.
        task = session.scalar(select(Task).where(
            Task.room_number == number, Task.kind == "cleaning", Task.status == "pending"
        ))
        if task is None:
            task = Task(room_number=number, description="Clean room", kind="cleaning")
            session.add(task)
        return task

    @app.post("/rooms/{number}/checkout", response_model=RoomResponse)
    def checkout(number: int, session: Session = Depends(get_session)):
        with session.begin():
            room = locked_room(session, number, "occupied")
            cleaning_task(session, number)
            room.status = "dirty"
            session.flush()
            result = RoomResponse.model_validate(room)
        return result

    @app.put("/rooms/{number}/cleaner", response_model=TaskResponse)
    def assign_cleaner(number: int, body: CleanerAssignment, session: Session = Depends(get_session)):
        with session.begin():
            locked_room(session, number, "dirty")
            task = cleaning_task(session, number)
            task.cleaner = body.cleaner
            session.flush()
            result = TaskResponse.model_validate(task)
        return result

    @app.post("/rooms/{number}/clean", response_model=RoomResponse)
    def clean(number: int, session: Session = Depends(get_session)):
        with session.begin():
            room = locked_room(session, number, "dirty")
            task = cleaning_task(session, number)
            task.status = "completed"
            room.status = "ready"
            session.flush()
            result = RoomResponse.model_validate(room)
        return result


    @app.post("/guest-requests", response_model=GuestReceipt, status_code=201)
    def submit_guest_request(body: GuestRequestCreate, request: Request,
                             session: Session = Depends(get_session)):
        with session.begin():
            locked_room(session, body.room_number, "occupied")
            original = GuestRequest(
                room_number=body.room_number, message=body.message,
                local_date=guest_requests.hotel_today(),
                timezone=str(guest_requests.hotel_timezone()),
                created_at=datetime.now(timezone.utc),
            )
            session.add(original)
            session.flush()
            receipt = GuestReceipt(id=original.id, room_number=original.room_number)
        # The original is committed and no request transaction is held across Gemini.
        try:
            guest_requests.process_request(request.app.state.engine, receipt.id, body.message)
        except guest_requests.RoomTargetMismatch:
            raise HTTPException(422, f"Requests can only be made for Room {body.room_number}")
        except SQLAlchemyError:
            # The original remains 'processing' if item persistence fails. Phase 5
            # can discover it; never claim the saved original was lost or retry it.
            logger.error("Guest items could not be saved; original retained")
        return receipt

    @app.get("/guest-requests/review", response_model=list[ReviewRequestResponse])
    def review_requests(session: Session = Depends(get_session)):
        # Include saved originals even if processing was interrupted. Never call Gemini here.
        return session.scalars(select(GuestRequest).where(
            GuestRequest.status.in_(("review", "processing")),
        ).order_by(GuestRequest.id)).all()

    @app.get("/rooms/{number}/notes", response_model=RoomNotesResponse)
    def room_notes(number: int, session: Session = Depends(get_session)):
        if session.get(Room, number) is None:
            raise HTTPException(404, f"Room {number} was not found.")
        today = guest_requests.hotel_today()
        notes = session.scalars(select(Note).where(
            Note.room_number == number,
            (Note.applies_on.is_(None)) | (Note.applies_on == today),
        ).order_by(Note.id)).all()
        return RoomNotesResponse(local_date=today, timezone=str(guest_requests.hotel_timezone()),
                                 notes=[NoteResponse.model_validate(note) for note in notes])

    return app


app = create_app()
