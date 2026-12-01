from fastapi.testclient import TestClient

from app.main import app


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_create_and_join_session() -> None:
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
        created = client.post("/api/v1/sessions", json=request)
        joined = client.post(
            "/api/v1/sessions/join",
            json={"pin_code": created.json()["pin_code"], "nickname": "Alice"},
        )

    assert created.status_code == 201
    assert joined.status_code == 200
    assert joined.json()["session_id"] == created.json()["session_id"]
