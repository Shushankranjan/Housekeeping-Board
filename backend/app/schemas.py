from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class RoomResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    number: int
    status: Literal["occupied", "dirty", "ready"]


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
