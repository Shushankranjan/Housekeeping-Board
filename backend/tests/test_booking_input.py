import pytest
from pydantic import ValidationError

from app.booking_input import BookingInput


def event(**changes):
    return dict(event_id="e1", type="checkout", room="101",
                occurred_at="2027-01-10T10:00:00Z") | changes


@pytest.mark.parametrize("changes", [
    {"event_id": ""}, {"event_id": " \t"}, {"event_id": 1},
    {"type": "arrival"}, {"room": ""}, {"room": "101.0"},
    {"room": 101}, {"room": True}, {"room": "١٠١"},
    {"room": "999999999999999999999999999"},
    {"occurred_at": "2027-01-10T10:00:00"},
    {"occurred_at": "not a timestamp"}, {"occurred_at": 1800000000},
    {"occurred_at": "1800000000"},
    {"occurred_at": "0001-01-01T00:00:00+01:00"},
    {"unexpected": True},
])
def test_invalid_booking_fields(changes):
    with pytest.raises(ValidationError):
        BookingInput.model_validate(event(**changes))


@pytest.mark.parametrize("field", ["event_id", "type", "room", "occurred_at"])
def test_required_booking_fields(field):
    body = event()
    del body[field]
    with pytest.raises(ValidationError):
        BookingInput.model_validate(body)


def test_timestamp_offsets_compare_as_instants():
    utc = BookingInput.model_validate(event())
    offset = BookingInput.model_validate(event(occurred_at="2027-01-10T15:30:00+05:30"))
    older = BookingInput.model_validate(event(occurred_at="2027-01-10T16:00:00+07:00"))
    assert utc.occurred_at == offset.occurred_at
    assert older.occurred_at < utc.occurred_at
