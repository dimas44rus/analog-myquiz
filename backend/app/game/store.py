from __future__ import annotations

import asyncio
import secrets
from collections.abc import Callable
from typing import TypeVar
from uuid import UUID

from app.game.domain import DomainError, GameEvent, GameSession, Player, Quiz, utc_now

T = TypeVar("T")
SessionCallback = Callable[[GameSession], T]


class SessionStore:
    """Development store for the first vertical slice.

    The domain API is deliberately storage-independent. This store will be replaced
    by the PostgreSQL/Redis adapters without changing WebSocket contracts.
    """

    def __init__(self) -> None:
        self._sessions: dict[UUID, GameSession] = {}
        self._pins: dict[str, UUID] = {}
        self._locks: dict[UUID, asyncio.Lock] = {}

    async def create(self, quiz: Quiz, host_user_id: str | None = None) -> GameSession:
        pin = await self._new_pin()
        session = GameSession(quiz=quiz, pin_code=pin, host_user_id=host_user_id)
        self._sessions[session.id] = session
        self._locks[session.id] = asyncio.Lock()
        self._pins[pin] = session.id
        return session

    async def get(self, session_id: UUID) -> GameSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise DomainError("SESSION_NOT_FOUND", "Игровая комната не найдена")
        return session

    async def get_by_pin(self, pin_code: str) -> GameSession:
        session_id = self._pins.get(pin_code)
        if session_id is None:
            raise DomainError("SESSION_NOT_FOUND", "Комната с таким PIN-кодом не найдена")
        return await self.get(session_id)

    async def mutate(self, session_id: UUID, callback: SessionCallback[T]) -> T:
        session = await self.get(session_id)
        async with self._locks[session_id]:
            return callback(session)

    async def snapshot(self, session_id: UUID, *, role: str, player_id: UUID | None) -> dict:
        return await self.mutate(
            session_id, lambda session: session.snapshot(role=role, player_id=player_id)
        )

    async def expire_all(self) -> list[tuple[GameSession, list[GameEvent]]]:
        expired: list[tuple[GameSession, list[GameEvent]]] = []
        for session_id, session in list(self._sessions.items()):
            async with self._locks[session_id]:
                events = session.expire()
                if events:
                    expired.append((session, events))
        return expired

    async def join(self, pin_code: str, nickname: str) -> tuple[GameSession, Player]:
        session = await self.get_by_pin(pin_code)
        async with self._locks[session.id]:
            player = session.add_player(nickname, secrets.token_urlsafe(32), now=utc_now())
            return session, player

    async def _new_pin(self) -> str:
        for _ in range(20):
            pin = f"{secrets.randbelow(1_000_000):06d}"
            if pin not in self._pins:
                return pin
        raise RuntimeError("Unable to allocate a unique session PIN")
