import asyncio
from uuid import UUID

from app.db import database
from app.main import app
from app.services.quiz_service import record_to_domain
from app.state import store
from fastapi.testclient import TestClient


def test_accounts_isolate_quizzes_and_history(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "test.db")
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")
    with TestClient(app) as client:
        first = client.post(
            "/api/auth/register", json={"username": "alice", "password": "password123"}
        )
        second = client.post(
            "/api/auth/register", json={"username": "bob", "password": "password123"}
        )
        assert first.status_code == second.status_code == 201
        a = {"Authorization": "Bearer " + first.json()["accessToken"]}
        b = {"Authorization": "Bearer " + second.json()["accessToken"]}
        payload = {
            "title": "Private quiz",
            "questions": [
                {
                    "text": "Question?",
                    "options": ["a", "b", "c", "d"],
                    "correct_option_index": 0,
                    "time_limit": 10,
                    "max_points": 2400,
                }
            ],
        }
        created = client.post("/api/quizzes", headers=a, json=payload)
        assert created.status_code == 201
        quiz_id = created.json()["id"]
        saved_quiz = database.get_quiz(quiz_id)
        assert saved_quiz is not None
        assert saved_quiz.questions[0].max_points == 2400
        assert record_to_domain(saved_quiz).questions[0].base_score == 2400
        assert quiz_id not in [quiz["id"] for quiz in client.get("/api/quizzes", headers=b).json()]
        assert client.delete(f"/api/quizzes/{quiz_id}", headers=b).status_code == 403
        assert client.post("/api/rooms", headers=b, json={"quiz_id": quiz_id}).status_code == 404
        room = client.post("/api/rooms", headers=a, json={"quiz_id": quiz_id}).json()
        guest_room = client.post("/api/rooms/guest", headers=a, json=payload)
        assert guest_room.status_code == 201
        guest_session = asyncio.run(store.get(UUID(guest_room.json()["session_id"])))
        assert guest_session.quiz.questions[0].base_score == 2400
        database.finish_game_session(room["session_id"], 2, "Winner")
        assert client.get("/api/auth/history", headers=a).json()[0]["winner_name"] == "Winner"
        assert client.get("/api/auth/history", headers=b).json() == []
        for seconds in (9, 61):
            payload["questions"][0]["time_limit"] = seconds
            assert client.post("/api/quizzes", headers=a, json=payload).status_code == 422
        for max_points in (0, 100001):
            payload["questions"][0]["time_limit"] = 30
            payload["questions"][0]["max_points"] = max_points
            assert client.post("/api/quizzes", headers=a, json=payload).status_code == 422
        assert (
            client.post(
                "/api/auth/login", json={"username": "alice", "password": "wrongpass"}
            ).status_code
            == 401
        )
        assert client.post("/api/auth/logout", headers=a).status_code == 204
        assert client.get("/api/auth/me", headers=a).status_code == 401


def test_player_history_and_guest_join(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "players.db")
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")
    with TestClient(app) as client:
        host = client.post(
            "/api/auth/register", json={"username": "host", "password": "password123"}
        ).json()
        player = client.post(
            "/api/auth/register", json={"username": "player", "password": "password123"}
        ).json()
        host_headers = {"Authorization": "Bearer " + host["accessToken"]}
        player_headers = {"Authorization": "Bearer " + player["accessToken"]}
        quiz = client.get("/api/quizzes", headers=host_headers).json()[0]
        room = client.post("/api/rooms", headers=host_headers, json={"quiz_id": quiz["id"]}).json()
        joined = client.post(
            "/api/v1/sessions/join",
            headers=player_headers,
            json={"pin_code": room["pin_code"], "nickname": "Player"},
        )
        assert joined.status_code == 200
        guest = client.post(
            "/api/v1/sessions/join", json={"pin_code": room["pin_code"], "nickname": "Guest"}
        )
        assert guest.status_code == 200
        assert client.get("/api/auth/player-history", headers=player_headers).json() == []
        ranking = [{"player_id": joined.json()["player_id"], "rank": 1, "score": 500}]
        database.finish_game_session(room["session_id"], 2, "Player", ranking)
        history = client.get("/api/auth/player-history", headers=player_headers).json()
        assert len(history) == 1
        assert (history[0]["quiz_title"], history[0]["rank"], history[0]["score"]) == (
            quiz["title"],
            1,
            500,
        )
        assert client.get("/api/auth/player-history", headers=host_headers).json() == []
        assert client.get("/api/auth/player-history").status_code == 401


def test_guest_demo_and_private_access(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "guest.db")
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")
    with TestClient(app) as client:
        demos = client.get("/api/quizzes/demo")
        assert demos.status_code == 200 and len(demos.json()) >= 3
        demo_id = demos.json()[0]["id"]
        assert client.get(f"/api/quizzes/demo/{demo_id}/questions").json()
        assert client.post(f"/api/rooms/guest/demo/{demo_id}").status_code == 401
        assert client.post("/api/rooms", json={"quiz_id": demo_id}).status_code == 401
        user = client.post(
            "/api/auth/register", json={"username": "owner", "password": "password123"}
        ).json()
        headers = {"Authorization": "Bearer " + user["accessToken"]}
        room = client.post(f"/api/rooms/guest/demo/{demo_id}", headers=headers)
        assert room.status_code == 201
        assert (
            client.post(
                "/api/v1/sessions/join",
                json={"pin_code": room.json()["pin_code"], "nickname": "Guest"},
            ).status_code
            == 200
        )
        payload = {
            "title": "Local",
            "questions": [
                {"text": "Question?", "options": ["a", "b", "c", "d"], "correct_option_index": 0}
            ],
        }
        private_id = client.post("/api/quizzes", headers=headers, json=payload).json()["id"]
        assert client.get(f"/api/quizzes/demo/{private_id}/questions").status_code == 404
        assert (
            client.post(f"/api/rooms/guest/demo/{private_id}", headers=headers).status_code == 404
        )
        assert client.post("/api/rooms/guest", json=payload).status_code == 401
        assert client.post("/api/rooms/guest", headers=headers, json=payload).status_code == 201
        assert client.post("/api/quizzes", json=payload).status_code == 401


def test_jwt_and_host_websocket_access(tmp_path, monkeypatch):
    from datetime import UTC, datetime, timedelta

    import jwt
    import pytest
    from starlette.websockets import WebSocketDisconnect

    monkeypatch.setattr(database, "DATABASE_PATH", tmp_path / "jwt.db")
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")
    monkeypatch.setenv("JWT_SECRET", "test-secret-at-least-32-bytes-long-123")
    with TestClient(app) as client:
        owner = client.post(
            "/api/auth/register", json={"username": "owner", "password": "password123"}
        ).json()
        other = client.post(
            "/api/auth/register", json={"username": "other", "password": "password123"}
        ).json()
        token = owner["accessToken"]
        assert len(token.split(".")) == 3
        headers = {"Authorization": "Bearer " + token}
        assert client.get("/api/auth/me", headers=headers).status_code == 200
        assert (
            client.get(
                "/api/auth/me", headers={"Authorization": "Bearer " + token + "x"}
            ).status_code
            == 401
        )
        expired = jwt.encode(
            {
                "sub": owner["user"]["id"],
                "iat": datetime.now(UTC) - timedelta(hours=2),
                "exp": datetime.now(UTC) - timedelta(hours=1),
                "jti": "expired",
            },
            "test-secret-at-least-32-bytes-long-123",
            algorithm="HS256",
        )
        assert (
            client.get("/api/auth/me", headers={"Authorization": "Bearer " + expired}).status_code
            == 401
        )
        demo = client.get("/api/quizzes/demo").json()[0]
        room = client.post("/api/rooms", headers=headers, json={"quiz_id": demo["id"]}).json()
        path = room["websocket_path"]
        guest = client.post(
            "/api/v1/sessions/join", json={"pin_code": room["pin_code"], "nickname": "Guest"}
        ).json()
        with client.websocket_connect(path) as ws:
            ws.send_json(
                {
                    "event": "connection.authenticate",
                    "payload": {"role": "PLAYER", "reconnect_token": guest["reconnect_token"]},
                }
            )
            assert ws.receive_json()["event"] == "connection.accepted"
            assert ws.receive_json()["event"] == "session.snapshot"

        def frame(jwt_token):
            return {
                "event": "connection.authenticate",
                "payload": {
                    "role": "HOST",
                    "access_token": room["host_token"],
                    "jwt_token": jwt_token,
                },
            }

        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(path) as ws:
                ws.send_json(frame(other["accessToken"]))
                ws.receive_json()
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(path) as ws:
                ws.send_json(frame(None))
                ws.receive_json()
        with client.websocket_connect(path) as ws:
            ws.send_json(frame(token))
            assert ws.receive_json()["event"] == "connection.accepted"
            assert ws.receive_json()["event"] == "session.snapshot"
            assert client.post("/api/auth/logout", headers=headers).status_code == 204
            ws.send_json({"event": "connection.heartbeat"})
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()
        assert client.get("/api/auth/me", headers=headers).status_code == 401
