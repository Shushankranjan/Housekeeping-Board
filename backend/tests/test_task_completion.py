"""Task completion uses the existing isolated PostgreSQL fixtures."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from app.main import create_app
from app.models import Task


def create_task(client, room=101):
    response = client.post('/tasks', json={'room_number': room, 'description': 'Bring towels'})
    assert response.status_code == 201
    return response.json()


@pytest.mark.parametrize('room,status', [(101, 'occupied'), (105, 'dirty')])
def test_complete_request_persists_and_preserves_other_data(client, engine, room, status):
    task = create_task(client, room)
    other = create_task(client, 102)
    response = client.post(f"/rooms/{room}/tasks/{task['id']}/complete")
    assert response.status_code == 200
    assert response.json() == dict(task, status='completed')
    with TestClient(create_app(engine)) as reopened:
        assert reopened.get(f"/tasks/{task['id']}").json() == dict(task, status='completed')
        assert reopened.get(f"/tasks/{other['id']}").json() == other
        assert reopened.get(f'/rooms/{room}').json()['status'] == status
    assert client.post(f"/rooms/{room}/tasks/{task['id']}/complete").status_code == 409


def test_ready_room_rejects_completion(client):
    task = create_task(client, 108)
    assert client.post(f"/rooms/108/tasks/{task['id']}/complete").status_code == 409
    assert client.get(f"/tasks/{task['id']}").json() == task
    assert client.get('/rooms/108').json()['status'] == 'ready'


def test_cleaning_task_still_requires_room_clean_action(client):
    assert client.post('/rooms/101/checkout').status_code == 200
    cleaning = client.get('/tasks').json()[0]
    assert client.post(f"/rooms/101/tasks/{cleaning['id']}/complete").status_code == 409
    assert client.get(f"/tasks/{cleaning['id']}").json() == cleaning
    assert client.get('/rooms/101').json()['status'] == 'dirty'
    assert client.post('/rooms/101/clean').status_code == 200


def test_unknown_or_wrong_room_task_is_unchanged(client):
    task = create_task(client)
    for room, id in [(999, task['id']), (102, task['id']), (101, 999999)]:
        assert client.post(f'/rooms/{room}/tasks/{id}/complete').status_code == 404
    assert client.get(f"/tasks/{task['id']}").json() == task


def test_failed_write_preserves_pending_task(client):
    task = create_task(client)
    def fail(mapper, connection, target):
        raise OperationalError('hidden', {}, Exception('private'))
    event.listen(Task, 'before_update', fail)
    try:
        response = client.post(f"/rooms/101/tasks/{task['id']}/complete")
        assert response.status_code == 503
        assert 'private' not in response.text
    finally:
        event.remove(Task, 'before_update', fail)
    assert client.get(f"/tasks/{task['id']}").json() == task
    assert client.get('/rooms/101').json()['status'] == 'occupied'
