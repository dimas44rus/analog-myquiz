from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.api.auth import user_from_token
from app.db import database
from app.game.domain import DomainError, GameEvent
from app.realtime.manager import Connection
from app.state import manager, store
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/ws", tags=["realtime"])


async def _record_if_finished(session) -> None:
    if session.state.value != "FINISHED":
        return
    ranking = session._finished_payload()["ranking"]
    await run_in_threadpool(
        database.finish_game_session,
        str(session.id),
        len(session.players),
        ranking[0]["nickname"] if ranking else None,
        ranking,
    )


def _error_event(session_id: UUID, error: DomainError, command_id: str | None = None) -> GameEvent:
    return GameEvent(
        event="error",
        payload={
            "code": error.code,
            "message": error.message,
            "retryable": error.retryable,
            "command_id": command_id,
        },
        sequence=0,
        state_version=0,
    )


async def _send_snapshot(connection: Connection, session_id: UUID) -> None:
    session = await store.get(session_id)
    snapshot = await store.snapshot(
        session_id, role=connection.role, player_id=connection.player_id
    )
    await connection.websocket.send_json(
        {
            "event": "session.snapshot",
            "event_id": str(uuid4()),
            "session_id": str(session.id),
            "connection_id": str(connection.connection_id),
            "sequence": session.event_sequence,
            "state_version": session.state_version,
            "server_time": datetime.now(UTC).isoformat(),
            "payload": snapshot,
        }
    )


@router.websocket("/sessions/{session_id}")
async def session_websocket(websocket: WebSocket, session_id: UUID) -> None:
    await websocket.accept()
    connection: Connection | None = None
    try:
        auth_message = await websocket.receive_json()
        if auth_message.get("event") != "connection.authenticate":
            await websocket.close(code=4401, reason="Authentication is required")
            return
        payload = auth_message.get("payload") or {}
        role = str(payload.get("role", "")).upper()
        session = await store.get(session_id)
        player_id: UUID | None = None
        jwt_token = payload.get("jwt_token")
        if role == "HOST":
            try:
                if not isinstance(jwt_token, str):
                    raise HTTPException(status_code=401)
                user = await run_in_threadpool(user_from_token, jwt_token)
            except HTTPException:
                await websocket.close(code=4401, reason="Valid JWT required")
                return
            if (
                user["id"] != session.host_user_id
                or payload.get("access_token") != session.host_token
            ):
                await websocket.close(code=4403, reason="Invalid host token")
                return
        elif role == "PLAYER":
            token = payload.get("reconnect_token")
            if not isinstance(token, str):
                await websocket.close(code=4403, reason="Reconnect token is required")
                return
            player = await store.mutate(session_id, lambda current: current.reconnect_player(token))
            player_id = player.id
        else:
            await websocket.close(code=4403, reason="Unknown role")
            return

        connection = await manager.add(session_id, websocket, role=role, player_id=player_id)
        accepted = GameEvent(
            event="connection.accepted",
            payload={
                "role": role,
                "connection_id": str(connection.connection_id),
                "heartbeat_interval_seconds": 15,
            },
            sequence=session.event_sequence,
            state_version=session.state_version,
        )
        await manager.send(connection, session, accepted)
        await _send_snapshot(connection, session_id)

        while True:
            message = await websocket.receive_json()
            if role == "HOST":
                try:
                    user = await run_in_threadpool(user_from_token, jwt_token)
                    if user["id"] != session.host_user_id:
                        raise HTTPException(status_code=403)
                except HTTPException:
                    await websocket.close(code=4401, reason="JWT expired or revoked")
                    return
            event_name = message.get("event")
            command_payload = message.get("payload") or {}
            command_id = command_payload.get("command_id")
            try:
                if event_name == "connection.heartbeat":
                    await websocket.send_json(
                        {
                            "event": "connection.heartbeat.ack",
                            "event_id": str(session.id),
                            "session_id": str(session.id),
                            "connection_id": str(connection.connection_id),
                            "sequence": session.event_sequence,
                            "state_version": session.state_version,
                            "server_time": session.state_started_at.isoformat()
                            if session.state_started_at
                            else None,
                            "payload": {},
                        }
                    )
                elif event_name == "connection.resync.request":
                    await _send_snapshot(connection, session_id)
                elif event_name == "host.game.start" and role == "HOST":
                    events = await store.mutate(
                        session_id,
                        lambda current: current.start(
                            expected_state_version=command_payload.get("expected_state_version", -1)
                        ),
                    )
                    session = await store.get(session_id)
                    await manager.broadcast(session, events)
                    await _record_if_finished(session)
                elif event_name == "host.game.advance" and role == "HOST":
                    events = await store.mutate(
                        session_id,
                        lambda current: current.advance(
                            expected_state_version=command_payload.get("expected_state_version", -1)
                        ),
                    )
                    session = await store.get(session_id)
                    await manager.broadcast(session, events)
                    await _record_if_finished(session)
                elif (
                    event_name == "player.answer.submit"
                    and role == "PLAYER"
                    and player_id is not None
                ):
                    if not isinstance(command_id, str) or not command_id:
                        raise DomainError("INVALID_PAYLOAD", "Для ответа требуется command_id")
                    events = await store.mutate(
                        session_id,
                        lambda current: current.submit_answer(
                            player_id=player_id,
                            question_id=UUID(command_payload["question_id"]),
                            selected_option_ids=[
                                UUID(value)
                                for value in command_payload.get("selected_option_ids", [])
                            ],
                            text_answer=command_payload.get("text_answer"),
                            command_id=str(command_id),
                        ),
                    )
                    session = await store.get(session_id)
                    await manager.broadcast(session, events)
                    await _record_if_finished(session)
                else:
                    raise DomainError("FORBIDDEN_ROLE", "Команда недоступна для этой роли")
            except (DomainError, KeyError, TypeError, ValueError) as error:
                if not isinstance(error, DomainError):
                    error = DomainError("INVALID_PAYLOAD", "Некорректный payload команды")
                current = await store.get(session_id)
                await manager.send(connection, current, _error_event(session_id, error, command_id))
    except WebSocketDisconnect:
        pass
    except DomainError as error:
        await websocket.close(code=4404, reason=error.message)
    finally:
        if connection is not None:
            manager.remove(session_id, connection.connection_id)
            if connection.player_id is not None:
                try:
                    await store.mutate(
                        session_id, lambda current: current.mark_disconnected(connection.player_id)
                    )
                except DomainError:
                    pass
