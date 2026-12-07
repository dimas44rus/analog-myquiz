from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.game.domain import GameEvent, GameSession
from fastapi import WebSocket


@dataclass(slots=True)
class Connection:
    websocket: WebSocket
    role: str
    player_id: UUID | None
    connection_id: UUID


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[UUID, dict[UUID, Connection]] = {}

    async def add(
        self, session_id: UUID, websocket: WebSocket, *, role: str, player_id: UUID | None
    ) -> Connection:
        connection = Connection(
            websocket=websocket, role=role, player_id=player_id, connection_id=uuid4()
        )
        self._connections.setdefault(session_id, {})[connection.connection_id] = connection
        return connection

    def remove(self, session_id: UUID, connection_id: UUID) -> Connection | None:
        session_connections = self._connections.get(session_id)
        if session_connections is None:
            return None
        connection = session_connections.pop(connection_id, None)
        if not session_connections:
            self._connections.pop(session_id, None)
        return connection

    async def send(self, connection: Connection, session: GameSession, event: GameEvent) -> None:
        payload = session.project_event(event, role=connection.role, player_id=connection.player_id)
        if payload is None:
            return
        await connection.websocket.send_json(
            {
                "event": event.event,
                "event_id": str(uuid4()),
                "session_id": str(session.id),
                "connection_id": str(connection.connection_id),
                "sequence": event.sequence,
                "state_version": event.state_version,
                "server_time": datetime.now(UTC).isoformat(),
                "payload": payload,
            }
        )

    async def broadcast(self, session: GameSession, events: list[GameEvent]) -> None:
        connections = list(self._connections.get(session.id, {}).values())
        for event in events:
            for connection in connections:
                await self.send(connection, session, event)
