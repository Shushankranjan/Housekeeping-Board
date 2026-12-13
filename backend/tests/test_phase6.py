"""Deployment communication checks; live Render/Neon verification remains manual."""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app import guest_requests
from app.main import create_app, get_session


ORIGIN = "https://housekeeping-board.example"


@pytest.mark.parametrize("method", ["GET", "POST", "PUT"])
def test_frontend_cors_preflight(engine, monkeypatch, method):
    monkeypatch.setenv("FRONTEND_ORIGIN", ORIGIN)
    with TestClient(create_app(engine)) as client:
        response = client.options("/rooms/103/cleaner", headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "content-type",
        })
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert "access-control-allow-credentials" not in response.headers
        assert "content-type" in response.headers["access-control-allow-headers"].lower()


def test_other_origin_is_not_allowed(engine, monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", ORIGIN)
    with TestClient(create_app(engine)) as client:
        response = client.options("/guest-requests", headers={
            "Origin": "https://other.example",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        assert response.status_code == 400
        assert "access-control-allow-origin" not in response.headers
        # CORS is browser policy, not API authentication.
        assert client.get("/rooms").status_code == 200


def test_unset_origin_preserves_local_api(engine, monkeypatch):
    monkeypatch.delenv("FRONTEND_ORIGIN", raising=False)
    with TestClient(create_app(engine)) as client:
        response = client.get("/rooms", headers={"Origin": ORIGIN})
        assert response.status_code == 200
        assert "access-control-allow-origin" not in response.headers


def test_database_error_is_safe_and_readable_by_frontend(engine, monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", ORIGIN)
    with TestClient(create_app(engine)) as client:
        def unavailable():
            raise OperationalError("private SQL", {}, Exception("private credential"))
            yield
        client.app.dependency_overrides[get_session] = unavailable
        response = client.get("/rooms", headers={"Origin": ORIGIN})
        assert response.status_code == 503
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert response.json() == {"detail": "Database unavailable. Please retry."}


def test_cross_origin_workflow_and_guest_paths_survive_restart(engine, monkeypatch):
    # PRD 6.2, 6.3, 6.extra1: real isolated PostgreSQL, controlled Gemini.
    monkeypatch.setenv("FRONTEND_ORIGIN", ORIGIN)
    calls = []
    def generate(message):
        calls.append(message)
        if message == "Can you bring the usual?":
            return json.dumps({"target_rooms": [], "certain": False, "items": []})
        return json.dumps({"target_rooms": [], "certain": True, "items": [
            {"kind": "task", "description": "Bring extra towels", "quantity": None,
             "timing": None, "applies_today": False},
            {"kind": "note", "description": "Skip cleaning today", "quantity": None,
             "timing": "today", "applies_today": True},
        ]})
    monkeypatch.setattr(guest_requests, "call_gemini", generate)
    headers = {"Origin": ORIGIN}
    with TestClient(create_app(engine)) as client:
        clear = client.post("/guest-requests", headers=headers, json={
            "room_number": 103,
            "message": "Can I have extra towels, and please skip cleaning today.",
        })
        assert clear.status_code == 201
        unclear = client.post("/guest-requests", headers=headers, json={
            "room_number": 102, "message": "Can you bring the usual?",
        })
        assert unclear.status_code == 201
        assert client.post("/rooms/103/checkout", headers=headers).status_code == 200
        assert client.put("/rooms/103/cleaner", headers=headers,
                          json={"cleaner": "Asha"}).status_code == 200
    with TestClient(create_app(engine)) as reopened:
        assert reopened.get("/rooms/103").json()["status"] == "dirty"
        tasks = reopened.get("/tasks").json()
        cleaning = next(task for task in tasks if task["kind"] == "cleaning")
        assert cleaning["cleaner"] == "Asha"
        assert reopened.post("/rooms/103/clean", headers=headers).status_code == 200
    with TestClient(create_app(engine)) as reopened:
        response = reopened.get("/rooms/103", headers=headers)
        assert response.headers["access-control-allow-origin"] == ORIGIN
        assert response.json()["status"] == "ready"
        tasks = reopened.get("/tasks").json()
        assert len(tasks) == 2
        assert next(task for task in tasks if task["kind"] == "cleaning")["status"] == "completed"
        assert next(task for task in tasks if task["kind"] == "request")["status"] == "pending"
        assert all(task["room_number"] == 103 for task in tasks)
        notes = reopened.get("/rooms/103/notes").json()
        assert len(notes["notes"]) == 1
        assert notes["notes"][0]["applies_on"] == notes["local_date"]
        assert reopened.get("/guest-requests/review").json() == [{
            "id": unclear.json()["id"], "room_number": 102,
            "message": "Can you bring the usual?", "status": "review",
        }]
    assert len(calls) == 2


def test_wildcard_origin_is_rejected(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", "*")
    with pytest.raises(ValueError, match="exact frontend origin"):
        create_app()
