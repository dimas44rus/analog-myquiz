from app.main import app
from fastapi.testclient import TestClient


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_and_join_session(tmp_path, monkeypatch) -> None:
    from app.db import database

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "sessions.db")
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")
    request = {
        "title": "Demo quiz",
        "intro_enabled": False,
        "questions": [
            {
                "prompt": "2 + 2 = ?",
                "options": [
                    {"text": "3", "is_correct": False},
                    {"text": "4", "is_correct": True},
                    {"text": "5", "is_correct": False},
                    {"text": "6", "is_correct": False},
                ],
            }
        ],
    }
    with TestClient(app) as client:
        assert client.post("/api/v1/sessions", json=request).status_code == 401
        user = client.post(
            "/api/auth/register", json={"username": "host", "password": "password123"}
        ).json()
        created = client.post(
            "/api/v1/sessions",
            json=request,
            headers={"Authorization": "Bearer " + user["accessToken"]},
        )
        joined = client.post(
            "/api/v1/sessions/join",
            json={"pin_code": created.json()["pin_code"], "nickname": "Alice"},
        )

    assert created.status_code == 201
    assert joined.status_code == 200
    assert joined.json()["session_id"] == created.json()["session_id"]
