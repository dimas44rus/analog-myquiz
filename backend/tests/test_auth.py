from fastapi.testclient import TestClient

from app.db import database
from app.main import app


def test_accounts_isolate_quizzes_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")
    with TestClient(app) as client:
        first = client.post("/api/auth/register", json={"username": "alice", "password": "password123"})
        second = client.post("/api/auth/register", json={"username": "bob", "password": "password123"})
        assert first.status_code == second.status_code == 201
        a = {"Authorization": "Bearer " + first.json()["token"]}
        b = {"Authorization": "Bearer " + second.json()["token"]}
        payload = {"title": "Private quiz", "questions": [{"text": "Question?", "options": ["a", "b", "c", "d"], "correct_option_index": 0, "time_limit": 10}]}
        created = client.post("/api/quizzes", headers=a, json=payload)
        assert created.status_code == 201
        quiz_id = created.json()["id"]
        assert quiz_id not in [quiz["id"] for quiz in client.get("/api/quizzes", headers=b).json()]
        assert client.delete(f"/api/quizzes/{quiz_id}", headers=b).status_code == 403
        assert client.post("/api/rooms", headers=b, json={"quiz_id": quiz_id}).status_code == 404
        room = client.post("/api/rooms", headers=a, json={"quiz_id": quiz_id}).json()
        database.finish_game_session(room["session_id"], 2, "Winner")
        assert client.get("/api/auth/history", headers=a).json()[0]["winner_name"] == "Winner"
        assert client.get("/api/auth/history", headers=b).json() == []
        for seconds in (9, 61):
            payload["questions"][0]["time_limit"] = seconds
            assert client.post("/api/quizzes", headers=a, json=payload).status_code == 422
        assert client.post("/api/auth/login", json={"username": "alice", "password": "wrongpass"}).status_code == 401
        assert client.post("/api/auth/logout", headers=a).status_code == 204
        assert client.get("/api/auth/me", headers=a).status_code == 401
