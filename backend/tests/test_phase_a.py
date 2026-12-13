"""Real PostgreSQL booking tests; all DDL is confined by the engine fixture."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import StringIO
import json
from pathlib import Path
from threading import Barrier, Event

import pytest
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, event, select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app import import_bookings
from app.booking import apply_event
from app.booking_input import BookingInput
from app.database import initialize_database
from app.models import BookingEvent, Room, Task


SAMPLE = Path(__file__).resolve().parents[1] / "events.jsonl"


def delivery(id="x", type="checkout", room="101", at="2027-01-10T10:00:00Z"):
    return BookingInput.model_validate(dict(event_id=id, type=type, room=room, occurred_at=at))


def snapshot(engine):
    with Session(engine) as session:
        return {
            "rooms": [(r.number, r.status, r.latest_booking_at.isoformat() if r.latest_booking_at else None)
                      for r in session.scalars(select(Room).order_by(Room.number))],
            "tasks": [(t.id, t.room_number, t.kind, t.status, t.cleaner, t.description)
                      for t in session.scalars(select(Task).order_by(Task.id))],
            "events": [(e.event_id, e.type, e.room_number, e.occurred_at.isoformat(), e.outcome)
                       for e in session.scalars(select(BookingEvent).order_by(BookingEvent.event_id))],
        }


def print_sample_state(engine, label):
    state = snapshot(engine)
    summary = {
        "run": label,
        "rooms": [{"room": number, "status": status,
                   "cleaning_tasks": sum(t[1] == number and t[2] == "cleaning" for t in state["tasks"])}
                  for number, status, _ in state["rooms"] if number in (101, 102)],
        "processed_events": len(state["events"]),
        "e3_outcome": next(e[4] for e in state["events"] if e[0] == "e3"),
    }
    print(json.dumps(summary))


def test_sample_file_and_replay(engine, client):
    # A.1, A.2, A.extra1. Fresh random test schema: both rooms have no tasks.
    assert client.get('/rooms/101').json()['status'] == 'occupied'
    assert client.get('/tasks').json() == []
    with SAMPLE.open(encoding="utf-8") as source:
        results = list(import_bookings.import_lines(engine, source))
    assert [r['outcome'] for r in results] == ['applied', 'duplicate', 'applied', 'stale']
    assert client.get('/rooms/101').json()['status'] == 'dirty'
    assert client.get('/rooms/102').json()['status'] == 'occupied'
    tasks = client.get('/tasks').json()
    assert len(tasks) == 1
    assert (tasks[0]['room_number'], tasks[0]['kind'], tasks[0]['status']) == (101, 'cleaning', 'pending')
    first = snapshot(engine)
    assert len(first['events']) == 3
    assert first['events'][-1][-1] == 'stale'
    print_sample_state(engine, "first")
    with SAMPLE.open(encoding="utf-8") as source:
        replay = list(import_bookings.import_lines(engine, source))
    assert [r['outcome'] for r in replay] == ['duplicate'] * 4
    assert snapshot(engine) == first
    initialize_database(engine)
    assert snapshot(engine) == first
    print_sample_state(engine, "replay")


@pytest.mark.parametrize('first_type', ['checkin', 'checkout'])
def test_equal_instant_keeps_first_applied(engine, client, first_type):
    other_type = 'checkout' if first_type == 'checkin' else 'checkin'
    assert apply_event(engine, delivery('first', first_type)) == 'applied'
    before = snapshot(engine)
    assert apply_event(engine, delivery('equal', other_type, at='2027-01-10T15:30:00+05:30')) == 'ignored'
    after = snapshot(engine)
    assert after['rooms'] == before['rooms']
    assert after['tasks'] == before['tasks']
    assert apply_event(engine, delivery('same-type', first_type)) == 'ignored'
    assert apply_event(engine, delivery('equal', other_type)) == 'duplicate'


def test_checkin_keeps_pending_cleaning_assignment_and_requests(engine, client):
    towel = client.post('/tasks', json={'room_number': 101, 'description': 'Towels'}).json()
    assert apply_event(engine, delivery('checkout')) == 'applied'
    assert client.put('/rooms/101/cleaner', json={'cleaner': 'Asha'}).status_code == 200
    before_tasks = snapshot(engine)['tasks']
    assert apply_event(engine, delivery('checkin', 'checkin', at='2027-01-10T11:00:00Z')) == 'applied'
    assert client.get('/rooms/101').json()['status'] == 'occupied'
    assert snapshot(engine)['tasks'] == before_tasks
    assert client.get(f"/tasks/{towel['id']}").json() == towel
    # A later checkout reuses the pending task and assignment.
    assert apply_event(engine, delivery('next-checkout', at='2027-01-10T12:00:00Z')) == 'applied'
    assert snapshot(engine)['tasks'] == before_tasks


@pytest.mark.parametrize('number', [105, 108])
def test_new_checkout_sets_dirty_and_creates_only_needed_task(engine, client, number):
    assert apply_event(engine, delivery(room=str(number))) == 'applied'
    assert client.get(f'/rooms/{number}').json()['status'] == 'dirty'
    assert len(client.get('/tasks').json()) == 1
    assert apply_event(engine, delivery('later', room=str(number), at='2027-01-10T11:00:00Z')) == 'applied'
    assert len(client.get('/tasks').json()) == 1
    assert client.post(f'/rooms/{number}/clean').status_code == 200
    assert apply_event(engine, delivery('next', room=str(number), at='2027-01-10T12:00:00Z')) == 'applied'
    assert [t['status'] for t in client.get('/tasks').json()] == ['completed', 'pending']


def test_stale_offsets_do_not_change_tasks_or_watermark(engine, client):
    assert apply_event(engine, delivery('new', 'checkin')) == 'applied'
    before = snapshot(engine)
    assert apply_event(engine, delivery('old', at='2027-01-10T16:00:00+07:00')) == 'stale'
    after = snapshot(engine)
    assert after['rooms'] == before['rooms']
    assert after['tasks'] == before['tasks']
    # Each room has an independent watermark.
    assert apply_event(engine, delivery('other', room='102', at='2027-01-09T10:00:00Z')) == 'applied'


def test_invalid_lines_report_number_and_continue_without_recording(engine, client):
    valid = dict(event_id='good', type='checkout', room='101', occurred_at='2027-01-10T10:00:00Z')
    lines = ['{bad\n', '\n', json.dumps(valid | {'event_id': 'bad', 'occurred_at': '2027-01-10T10:00:00'}),
             json.dumps(valid | {'event_id': 'missing-room', 'room': '999'}), json.dumps(valid)]
    results = list(import_bookings.import_lines(engine, lines))
    assert [r['line'] for r in results] == [1, 2, 3, 4, 5]
    assert [r['outcome'] for r in results] == ['invalid'] * 4 + ['applied']
    assert all(r['reason'] for r in results[:4])
    assert 'occurred_at' in results[2]['reason']
    assert '999' in results[3]['reason']
    assert [e[0] for e in snapshot(engine)['events']] == ['good']


def test_duplicate_id_is_global_even_when_payload_changes(engine, client):
    assert apply_event(engine, delivery('id')) == 'applied'
    before = snapshot(engine)
    assert apply_event(engine, delivery('id', 'checkin', '102', '2027-01-11T10:00:00Z')) == 'duplicate'
    assert snapshot(engine) == before
    with Session(engine) as session, pytest.raises(IntegrityError), session.begin():
        session.add(BookingEvent(event_id='id', type='checkin', room_number=102,
                                occurred_at=datetime.now(timezone.utc), outcome='applied'))
        session.flush()


@pytest.mark.parametrize('failure_target', [Task, Room])
def test_write_failure_rolls_back_id_timestamp_and_state(engine, client, failure_target):
    before = snapshot(engine)
    def fail(mapper, connection, target):
        raise OperationalError('hidden', {}, Exception('private'))
    hook = 'before_insert' if failure_target is Task else 'before_update'
    event.listen(failure_target, hook, fail)
    try:
        with pytest.raises(OperationalError):
            apply_event(engine, delivery())
    finally:
        event.remove(failure_target, hook, fail)
    assert snapshot(engine) == before
    assert apply_event(engine, delivery()) == 'applied'


def concurrent(engine, deliveries):
    barrier = Barrier(len(deliveries))
    def run(body):
        barrier.wait(timeout=10)
        return apply_event(engine, body)
    with ThreadPoolExecutor(max_workers=len(deliveries)) as pool:
        futures = [pool.submit(run, body) for body in deliveries]
        return [future.result(timeout=20) for future in futures]


@pytest.mark.parametrize('other_room', ['101', '102'])
def test_overlapping_duplicate_deliveries(engine, client, other_room):
    results = concurrent(engine, [delivery(), delivery(room=other_room)])
    assert sorted(results) == ['applied', 'duplicate']
    state = snapshot(engine)
    assert len(state['events']) == 1
    assert len(state['tasks']) == 1
    winner = state['events'][0][2]
    assert state['tasks'][0][1] == winner
    assert next(status for number, status, _ in state['rooms'] if number == winner) == 'dirty'
    loser = 102 if winner == 101 else 101
    assert next(status for number, status, _ in state['rooms'] if number == loser) == 'occupied'


def test_overlapping_sample_imports(engine, client):
    barrier = Barrier(2)
    def run():
        barrier.wait(timeout=10)
        with SAMPLE.open(encoding='utf-8') as source:
            return list(import_bookings.import_lines(engine, source))
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(run) for _ in range(2)]
        results = [r for future in futures for r in future.result(timeout=20)]
    assert sum(r['outcome'] == 'applied' for r in results) == 2
    assert sum(r['outcome'] == 'stale' for r in results) == 1
    assert sum(r['outcome'] == 'duplicate' for r in results) == 5
    state = snapshot(engine)
    assert len(state['events']) == 3
    assert len(state['tasks']) == 1
    assert state['tasks'][0][1:4] == (101, 'cleaning', 'pending')
    assert client.get('/rooms/102').json()['status'] == 'occupied'


def test_concurrent_newer_and_older_same_room(engine, client):
    results = concurrent(engine, [delivery('old'), delivery('new', 'checkin', at='2027-01-10T11:00:00Z')])
    assert results[1] == 'applied'
    assert results[0] in ('applied', 'stale')
    assert client.get('/rooms/101').json()['status'] == 'occupied'
    state = snapshot(engine)
    assert len(state['events']) == 2
    assert len(state['tasks']) == (1 if results[0] == 'applied' else 0)
    # PostgreSQL returns TIMESTAMPTZ in the connection's session timezone.
    # Compare the instant, independently of its displayed UTC offset.
    assert datetime.fromisoformat(state['rooms'][0][2]) == datetime(
        2027, 1, 10, 11, tzinfo=timezone.utc
    )


def test_waiting_event_reads_watermark_after_lock_is_acquired(engine, client):
    # Hold a competing transaction open so the incoming checkout must wait.
    attempting_lock = Event()
    def observe(conn, cursor, statement, parameters, context, executemany):
        if 'FOR UPDATE' in statement:
            attempting_lock.set()
    listening = False
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            with Session(engine) as session, session.begin():
                room = session.scalar(select(Room).where(Room.number == 101).with_for_update())
                room.latest_booking_at = datetime(2027, 1, 10, 11, tzinfo=timezone.utc)
                room.status = 'occupied'
                session.add(BookingEvent(event_id='new', type='checkin', room_number=101,
                                         occurred_at=room.latest_booking_at, outcome='applied'))
                event.listen(engine, 'before_cursor_execute', observe)
                listening = True
                future = pool.submit(apply_event, engine, delivery('waiting'))
                assert attempting_lock.wait(timeout=10)
                assert not future.done()
            assert future.result(timeout=20) == 'stale'
    finally:
        if listening:
            event.remove(engine, 'before_cursor_execute', observe)
    assert client.get('/rooms/101').json()['status'] == 'occupied'
    assert snapshot(engine)['tasks'] == []


def test_concurrent_equal_timestamps_only_one_applies(engine, client):
    results = concurrent(engine, [delivery('a'), delivery('b', 'checkin')])
    assert sorted(results) == ['applied', 'ignored']
    state = snapshot(engine)
    assert client.get('/rooms/101').json()['status'] == ('dirty' if results[0] == 'applied' else 'occupied')
    assert len(state['tasks']) == (1 if results[0] == 'applied' else 0)


def test_upgrade_preserves_existing_status_tasks_and_assignment(engine):
    old = MetaData()
    rooms = Table('rooms', old, Column('number', Integer, primary_key=True),
                  Column('status', String(20), nullable=False))
    tasks = Table('tasks', old, Column('id', Integer, primary_key=True),
                  Column('room_number', Integer, nullable=False), Column('description', Text, nullable=False),
                  Column('status', String(20), nullable=False), Column('kind', String(20), nullable=False),
                  Column('cleaner', String(40)))
    old.create_all(engine)
    with engine.begin() as conn:
        conn.execute(rooms.insert(), [{'number': 101, 'status': 'dirty'}, {'number': 102, 'status': 'ready'}])
        conn.execute(tasks.insert().values(id=42, room_number=101, description='Saved cleaning',
                                          status='pending', kind='cleaning', cleaner='Ben'))
    for _ in range(2):
        initialize_database(engine)
        state = snapshot(engine)
        assert state['rooms'][:2] == [(101, 'dirty', None), (102, 'ready', None)]
        assert state['tasks'] == [(42, 101, 'cleaning', 'pending', 'Ben', 'Saved cleaning')]
        assert state['events'] == []


def test_cli_path_and_exit_codes(engine, client, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(import_bookings, 'application_engine', lambda: engine)
    assert import_bookings.main([str(SAMPLE)]) == 0
    output = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [r['outcome'] for r in output] == ['applied', 'duplicate', 'applied', 'stale']
    invalid = tmp_path / 'invalid.jsonl'
    invalid.write_text('{bad\n', encoding='utf-8')
    assert import_bookings.main([str(invalid)]) == 1
    assert json.loads(capsys.readouterr().out)['line'] == 1
    assert import_bookings.main([str(tmp_path / 'absent')]) == 1
    assert 'could not be read' in capsys.readouterr().err


def test_import_stops_on_database_failure_and_replays_prior_commits(engine, client):
    def fail(mapper, connection, target):
        if target.room_number == 102:
            raise OperationalError('hidden', {}, Exception('private'))
    event.listen(Task, 'before_insert', fail)
    data = '\n'.join(json.dumps(dict(event_id=id, type='checkout', room=room,
                                   occurred_at='2027-01-10T10:00:00Z'))
                     for id, room in [('one', '101'), ('two', '102')])
    try:
        iterator = import_bookings.import_lines(engine, StringIO(data))
        assert next(iterator)['outcome'] == 'applied'
        with pytest.raises(RuntimeError, match='line 2: database operation failed'):
            next(iterator)
    finally:
        event.remove(Task, 'before_insert', fail)
    assert len(snapshot(engine)['events']) == 1
    assert [r['outcome'] for r in import_bookings.import_lines(engine, StringIO(data))] == ['duplicate', 'applied']

