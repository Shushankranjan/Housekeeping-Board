"""Validation for the JSONL booking event contract."""
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


class BookingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str
    type: Literal["checkin", "checkout"]
    room: str
    occurred_at: datetime

    @field_validator("event_id")
    @classmethod
    def nonblank_id(cls, value):
        if not value.strip():
            raise ValueError("event_id must not be blank")
        return value  # IDs are opaque; do not merge distinct IDs by trimming.

    @field_validator("room")
    @classmethod
    def room_number(cls, value):
        if not value or not value.isascii() or not value.isdecimal():
            raise ValueError("room must be a room-number string")
        if len(value) > 10 or int(value) > 2147483647:
            raise ValueError("room number is outside the supported integer range")
        return value

    @field_validator("occurred_at", mode="before")
    @classmethod
    def timestamp_string(cls, value):
        if not isinstance(value, str):
            raise ValueError("occurred_at must be a timezone-aware timestamp string")
        try:
            return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        except ValueError:
            raise ValueError("occurred_at must be an ISO 8601 timestamp") from None

    @field_validator("occurred_at")
    @classmethod
    def aware_timestamp(cls, value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone offset")
        try:
            return value.astimezone(timezone.utc)
        except OverflowError:
            raise ValueError("occurred_at is outside the supported UTC datetime range") from None
