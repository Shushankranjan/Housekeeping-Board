from datetime import date

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    number: int
    status: Literal["occupied", "dirty", "ready"]
    expected_arrival_date: date | None


class HotelDateResponse(BaseModel):
    local_date: date
    timezone: str


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_number: int = Field(strict=True)
    description: str

    @field_validator("description")
    @classmethod
    def nonblank_description(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Task description must not be blank.")
        return value


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    room_number: int
    description: str
    status: Literal["pending", "completed"]
    kind: Literal["request", "cleaning"]
    cleaner: str | None


CleanerName = Literal["Asha", "Ben", "Cara"]
CLEANERS: tuple[CleanerName, ...] = ("Asha", "Ben", "Cara")


class CleanerAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    cleaner: CleanerName


class GuestRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    room_number: int = Field(strict=True)
    message: str

    @field_validator("message")
    @classmethod
    def nonblank_message(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message must not be blank.")
        return value  # Preserve the original wording, including whitespace.


class InterpretedItem(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    kind: Literal["task", "note"]
    description: str = Field(min_length=1)
    quantity: str | None
    timing: str | None
    applies_today: bool

    @field_validator("description", "quantity", "timing")
    @classmethod
    def nonblank_item_text(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Item text must not be blank.")
        return value


class TargetRoom(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    room_number: int = Field(description="A room explicitly targeted by the request, never a quantity or time.")
    evidence: str = Field(min_length=1, description="Verbatim message excerpt establishing this room as a destination.")

    @field_validator("evidence")
    @classmethod
    def nonblank_evidence(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Room evidence must not be blank.")
        return value


class Interpretation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    certain: bool
    target_rooms: list[TargetRoom] = Field(
        description="Every explicitly requested room destination; empty if the message omits a destination."
    )
    items: list[InterpretedItem]


class GuestReceipt(BaseModel):
    id: int
    room_number: int
    message: str = "Message received. Fulfilment is not guaranteed."


class NoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    room_number: int
    description: str
    applies_on: date | None


class RoomNotesResponse(BaseModel):
    local_date: date
    timezone: str
    notes: list[NoteResponse]


class ReviewRequestResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    room_number: int
    message: str
    status: Literal["review", "processing"]
