from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, MetaData, String, Table, Text, event
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import Task


def room_tasks(client, number):
    return [task for task in client.get('/tasks').json() if task['room_number'] == number]


def test_checkout_assignment_clean_and_restart(client, engine):
    # PRD 3.1–3.3, 3.extra2; ordinary requests must remain pending.
    towel = client.post('/tasks', json={'room_number': 101, 'description': 'Bring towels'}).json()
    assert client.get('/cleaners').json() == ['Asha', 'Ben', 'Cara']
    arrival = client.get('/rooms/101').json()['expected_arrival_date']
    checkout = client.post('/rooms/101/checkout')
    assert checkout.status_code == 200
    assert checkout.json() == {'number': 101, 'status': 'dirty', 'expected_arrival_date': arrival}
    tasks = room_tasks(client, 101)
    cleaning = next(task for task in tasks if task['kind'] == 'cleaning')
    assert cleaning['status'] == 'pending'
    assert cleaning['cleaner'] is None
    assigned = client.put('/rooms/101/cleaner', json={'cleaner': 'Asha'})
    assert assigned.status_code == 200
    assert assigned.json()['id'] == cleaning['id']
    assert assigned.json()['cleaner'] == 'Asha'
    assert room_tasks(client, 102) == []
    with TestClient(create_app(engine)) as reopened:
        assert reopened.get('/rooms/101').json()['status'] == 'dirty'
        assert reopened.get(f"/tasks/{cleaning['id']}").json()['cleaner'] == 'Asha'
        assert reopened.post('/rooms/101/clean').status_code == 200
    with TestClient(create_app(engine)) as restarted:
        assert restarted.get('/rooms/101').json()['status'] == 'ready'
        final = restarted.get(f"/tasks/{cleaning['id']}").json()
        assert final['status'] == 'completed'
        assert final['cleaner'] == 'Asha'
        assert restarted.get(f"/tasks/{towel['id']}").json() == towel


@pytest.mark.parametrize('assign', [False, True])
def test_seeded_dirty_room_without_task(client, assign):
    assert room_tasks(client, 105) == []
    if assign:
        assert client.put('/rooms/105/cleaner', json={'cleaner': 'Ben'}).status_code == 200
        assert client.put('/rooms/105/cleaner', json={'cleaner': 'Cara'}).status_code == 200
        assert len(room_tasks(client, 105)) == 1
    assert client.post('/rooms/105/clean').status_code == 200
    assert client.get('/rooms/105').json()['status'] == 'ready'
    tasks = room_tasks(client, 105)
    assert len(tasks) == 1
    assert tasks[0]['kind'] == 'cleaning'
    assert tasks[0]['status'] == 'completed'
    assert tasks[0]['cleaner'] == ('Cara' if assign else None)


@pytest.mark.parametrize('path,method,body', [
    ('/rooms/105/checkout', 'post', None),
    ('/rooms/108/checkout', 'post', None),
    ('/rooms/101/clean', 'post', None),
    ('/rooms/108/clean', 'post', None),
    ('/rooms/101/cleaner', 'put', {'cleaner': 'Asha'}),
    ('/rooms/108/cleaner', 'put', {'cleaner': 'Asha'}),
])
def test_invalid_state_is_unchanged(client, path, method, body):
    before = client.get('/rooms').json()
    response = client.request(method, path, **({'json': body} if body else {}))
    assert response.status_code == 409
    assert response.json()['detail']
    assert client.get('/rooms').json() == before
    assert client.get('/tasks').json() == []


@pytest.mark.parametrize('action,method,body', [
    ('checkout', 'post', None), ('clean', 'post', None),
    ('cleaner', 'put', {'cleaner': 'Asha'}),
])
def test_unknown_room_action(client, action, method, body):
    response = client.request(method, f'/rooms/999/{action}', **({'json': body} if body else {}))
    assert response.status_code == 404
    assert '999' in response.json()['detail']
    assert client.get('/tasks').json() == []


@pytest.mark.parametrize('body', [
    {'cleaner': ''}, {'cleaner': 'Unknown'}, {}, {'cleaner': 'Ben', 'status': 'ready'},
])
def test_invalid_cleaner_does_not_create_task(client, body):
    assert client.put('/rooms/105/cleaner', json=body).status_code == 422
    assert client.get('/rooms/105').json()['status'] == 'dirty'
    assert client.get('/tasks').json() == []


def test_repeated_actions(client):
    assert client.post('/rooms/101/checkout').status_code == 200
    assert client.post('/rooms/101/checkout').status_code == 409
    assert len(room_tasks(client, 101)) == 1
    assert client.post('/rooms/101/clean').status_code == 200
    before = room_tasks(client, 101)
    assert client.post('/rooms/101/clean').status_code == 409
    assert room_tasks(client, 101) == before


def test_simultaneous_checkout(client, engine):
    # PRD 3.extra1: separate HTTP clients/connections, real PostgreSQL locks.
    barrier = Barrier(2)
    with TestClient(create_app(engine)) as second:
        def checkout(http):
            barrier.wait(timeout=10)
            return http.post('/rooms/101/checkout').status_code
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(checkout, http) for http in (client, second)]
            assert sorted(future.result(timeout=20) for future in futures) == [200, 409]
    assert client.get('/rooms/101').json()['status'] == 'dirty'
    tasks = room_tasks(client, 101)
    assert len(tasks) == 1
    assert tasks[0]['kind'] == 'cleaning'
    assert tasks[0]['status'] == 'pending'


def test_failed_task_insert_rolls_back_checkout(client):
    # PRD 3.extra3: inject a database write failure, not a fake successful API.
    def fail_insert(mapper, connection, target):
        if target.kind == 'cleaning':
            raise OperationalError('hidden', {}, Exception('private'))
    event.listen(Task, 'before_insert', fail_insert)
    try:
        response = client.post('/rooms/101/checkout')
        assert response.status_code == 503
        assert 'private' not in response.text
    finally:
        event.remove(Task, 'before_insert', fail_insert)
    assert client.get('/rooms/101').json()['status'] == 'occupied'
    assert client.get('/tasks').json() == []


def test_failed_completion_rolls_back_room_and_task(client):
    assert client.post('/rooms/101/checkout').status_code == 200
    def fail_update(mapper, connection, target):
        raise OperationalError('hidden', {}, Exception('private'))
    event.listen(Task, 'before_update', fail_update)
    try:
        assert client.post('/rooms/101/clean').status_code == 503
    finally:
        event.remove(Task, 'before_update', fail_update)
    assert client.get('/rooms/101').json()['status'] == 'dirty'
    assert room_tasks(client, 101)[0]['status'] == 'pending'


def test_unique_active_cleaning_constraint(client, engine):
    assert client.post('/rooms/101/checkout').status_code == 200
    with Session(engine) as session:
        with pytest.raises(IntegrityError), session.begin():
            session.add(Task(room_number=101, description='Duplicate cleaning', kind='cleaning'))
            session.flush()
    assert len(room_tasks(client, 101)) == 1


def test_upgrade_preserves_phase1_data(engine):
    # Build the original schema only within the fixture's isolated test schema.
    old = MetaData()
    rooms = Table('rooms', old, Column('number', Integer, primary_key=True),
                  Column('status', String(20), nullable=False))
    tasks = Table('tasks', old, Column('id', Integer, primary_key=True),
                  Column('room_number', Integer, nullable=False),
                  Column('description', Text, nullable=False),
                  Column('status', String(20), nullable=False))
    old.create_all(engine)
    with engine.begin() as connection:
        connection.execute(rooms.insert().values(number=101, status='ready'))
        connection.execute(tasks.insert().values(room_number=101, description='Saved task', status='pending'))
    for _ in range(2):
        with TestClient(create_app(engine)) as http:
            assert http.get('/rooms/101').json()['status'] == 'ready'
            saved = room_tasks(http, 101)
            assert len(saved) == 1
            assert saved[0]['description'] == 'Saved task'
            assert saved[0]['kind'] == 'request'
            assert saved[0]['cleaner'] is None
            assert http.post('/rooms/102/checkout').status_code in (200, 409)
            assert len(room_tasks(http, 102)) == 1
