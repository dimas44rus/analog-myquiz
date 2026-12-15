from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from math import floor
from typing import Any
from uuid import UUID, uuid4

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(UTC)


class GameState(StrEnum):
    LOBBY = "LOBBY"
    QUESTION_INTRO = "QUESTION_INTRO"
    QUESTION_ACTIVE = "QUESTION_ACTIVE"
    ANSWER_REVEAL = "ANSWER_REVEAL"
    LEADERBOARD = "LEADERBOARD"
    FINISHED = "FINISHED"


class PlayerStatus(StrEnum):
    CONNECTED = "CONNECTED"
    DISCONNECTED = "DISCONNECTED"
    FINISHED = "FINISHED"
    KICKED = "KICKED"


class DomainError(Exception):
    def __init__(self, code: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass(frozen=True, slots=True)
class AnswerOption:
    id: UUID
    position: int
    text: str
    is_correct: bool


@dataclass(frozen=True, slots=True)
class Question:
    id: UUID
    position: int
    prompt: str
    options: tuple[AnswerOption, ...]
    explanation: str | None
    time_limit_seconds: int
    base_score: int
    allow_multiple_answers: bool
    media_url: str | None = None
    question_type: str = "choice"

    def __post_init__(self) -> None:
        if len(self.options) != 4:
            raise ValueError("Each question must have exactly four options")
        positions = {option.position for option in self.options}
        if positions != {1, 2, 3, 4}:
            raise ValueError("Question options must use positions 1 through 4")
        if not any(option.is_correct for option in self.options):
            raise ValueError("Question must have at least one correct option")
        if (
            not self.allow_multiple_answers
            and sum(option.is_correct for option in self.options) != 1
        ):
            raise ValueError("Single-answer questions must have exactly one correct option")
        if self.allow_multiple_answers and sum(option.is_correct for option in self.options) < 2:
            raise ValueError("Multiple-answer questions must have at least two correct options")
        if not 5 <= self.time_limit_seconds <= 300:
            raise ValueError("Question time limit must be between 5 and 300 seconds")
        if self.base_score < 1:
            raise ValueError("Question base score must be positive")

    @property
    def correct_option_ids(self) -> frozenset[UUID]:
        return frozenset(option.id for option in self.options if option.is_correct)


@dataclass(frozen=True, slots=True)
class Quiz:
    id: UUID
    title: str
    questions: tuple[Question, ...]
    intro_enabled: bool = True
    intro_duration_seconds: int = 3
    answer_reveal_duration_seconds: int = 8
    leaderboard_duration_seconds: int = 8

    def __post_init__(self) -> None:
        if not self.questions:
            raise ValueError("Quiz must have at least one question")
        if {question.position for question in self.questions} != set(
            range(1, len(self.questions) + 1)
        ):
            raise ValueError("Quiz question positions must be continuous")


@dataclass(slots=True)
class Player:
    id: UUID
    nickname: str
    reconnect_token: str
    status: PlayerStatus = PlayerStatus.CONNECTED
    score: int = 0
    correct_answers: int = 0
    answered_questions: int = 0
    joined_at: datetime = field(default_factory=utc_now)
    last_seen_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True, slots=True)
class AnswerRecord:
    player_id: UUID
    question_id: UUID
    selected_option_ids: frozenset[UUID]
    response_ms: int
    is_correct: bool
    awarded_points: int
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class GameEvent:
    event: str
    payload: dict[str, Any]
    sequence: int
    state_version: int
    target_role: str | None = None
    target_player_id: UUID | None = None


def calculate_points(
    *, is_correct: bool, base_score: int, response_ms: int, time_limit_seconds: int
) -> int:
    if not is_correct:
        return 0
    time_limit_ms = time_limit_seconds * 1000
    ratio = max(0.0, min(1.0, 1.0 - response_ms / time_limit_ms))
    multiplier = 0.5 + 0.5 * ratio
    return floor(base_score * multiplier + 0.5)


@dataclass(slots=True)
class GameSession:
    quiz: Quiz
    pin_code: str
    id: UUID = field(default_factory=uuid4)
    host_token: str = field(default_factory=lambda: uuid4().hex + uuid4().hex)
    host_user_id: str | None = None
    state: GameState = GameState.LOBBY
    state_version: int = 0
    event_sequence: int = 0
    current_question_index: int | None = None
    state_started_at: datetime | None = None
    state_deadline_at: datetime | None = None
    players: dict[UUID, Player] = field(default_factory=dict)
    answers: dict[tuple[UUID, UUID], AnswerRecord] = field(default_factory=dict)
    expected_player_ids: set[UUID] = field(default_factory=set)
    processed_commands: dict[str, tuple[GameEvent, ...]] = field(default_factory=dict)

    def add_player(
        self, nickname: str, reconnect_token: str, *, now: datetime | None = None
    ) -> Player:
        self._expire(now or utc_now())
        if self.state is not GameState.LOBBY:
            raise DomainError("INVALID_STATE", "Нельзя подключить игрока после старта игры")
        normalized = nickname.strip().casefold()
        if not 2 <= len(normalized) <= 32:
            raise DomainError("INVALID_PAYLOAD", "Никнейм должен содержать от 2 до 32 символов")
        if any(player.nickname.casefold() == normalized for player in self.players.values()):
            raise DomainError("NICKNAME_TAKEN", "Этот никнейм уже занят в комнате")
        player = Player(id=uuid4(), nickname=nickname.strip(), reconnect_token=reconnect_token)
        self.players[player.id] = player
        return player

    def reconnect_player(self, token: str, *, now: datetime | None = None) -> Player:
        current = now or utc_now()
        for player in self.players.values():
            if player.reconnect_token == token and player.status is not PlayerStatus.KICKED:
                player.status = PlayerStatus.CONNECTED
                player.last_seen_at = current
                return player
        raise DomainError("UNAUTHORIZED", "Недействительный reconnect-токен")

    def player_joined_event(self, player: Player) -> GameEvent:
        return self._event(
            "lobby.player.joined",
            {
                "player": {
                    "player_id": str(player.id),
                    "nickname": player.nickname,
                    "joined_at": player.joined_at.isoformat(),
                },
                "players_count": len(self.players),
            },
        )

    def mark_disconnected(self, player_id: UUID, *, now: datetime | None = None) -> None:
        player = self._player(player_id)
        if player.status is not PlayerStatus.KICKED:
            player.status = PlayerStatus.DISCONNECTED
            player.last_seen_at = now or utc_now()

    def start(self, *, expected_state_version: int, now: datetime | None = None) -> list[GameEvent]:
        current = now or utc_now()
        events = self._expire(current)
        self._expect_version(expected_state_version)
        if self.state is not GameState.LOBBY:
            raise DomainError("INVALID_STATE", "Игра уже запущена")
        self.current_question_index = 0
        self.expected_player_ids = {
            player.id
            for player in self.players.values()
            if player.status is not PlayerStatus.KICKED
        }
        if self.quiz.intro_enabled and self.quiz.intro_duration_seconds > 0:
            return events + self._enter_state(
                GameState.QUESTION_INTRO, current, self.quiz.intro_duration_seconds
            )
        return events + self._enter_active(current)

    def advance(
        self, *, expected_state_version: int, now: datetime | None = None
    ) -> list[GameEvent]:
        current = now or utc_now()
        events = self._expire(current)
        self._expect_version(expected_state_version)
        if self.state is GameState.ANSWER_REVEAL:
            return (
                events
                + self._enter_state(
                    GameState.LEADERBOARD, current, self.quiz.leaderboard_duration_seconds
                )
                + [self._event("leaderboard.updated", self._leaderboard_payload())]
            )
        if self.state is GameState.LEADERBOARD:
            assert self.current_question_index is not None
            next_index = self.current_question_index + 1
            if next_index >= len(self.quiz.questions):
                self.current_question_index = None
                self.state_deadline_at = None
                return (
                    events
                    + self._enter_state(GameState.FINISHED, current, None)
                    + [self._event("game.finished", self._finished_payload())]
                )
            self.current_question_index = next_index
            if self.quiz.intro_enabled and self.quiz.intro_duration_seconds > 0:
                return events + self._enter_state(
                    GameState.QUESTION_INTRO, current, self.quiz.intro_duration_seconds
                )
            return events + self._enter_active(current)
        raise DomainError("INVALID_STATE", "Кнопка «Далее» недоступна на этом экране")

    def submit_answer(
        self,
        *,
        player_id: UUID,
        question_id: UUID,
        selected_option_ids: Iterable[UUID],
        command_id: str,
        text_answer: str | None = None,
        now: datetime | None = None,
    ) -> list[GameEvent]:
        current = now or utc_now()
        events = self._expire(current)
        if command_id in self.processed_commands:
            return list(self.processed_commands[command_id])
        if self.state is not GameState.QUESTION_ACTIVE:
            raise DomainError("QUESTION_CLOSED", "Сейчас нельзя отправить ответ")
        player = self._player(player_id)
        if player.status is PlayerStatus.KICKED:
            raise DomainError("FORBIDDEN_ROLE", "Игрок исключён из комнаты")
        question = self.current_question
        if question.id != question_id:
            raise DomainError("QUESTION_MISMATCH", "Ответ относится не к текущему вопросу")
        key = (player_id, question_id)
        if key in self.answers:
            raise DomainError("ALREADY_ANSWERED", "Ответ на этот вопрос уже принят")
        selected = frozenset(selected_option_ids)
        valid_option_ids = {option.id for option in question.options}
        if question.question_type == "text":
            if (
                not isinstance(text_answer, str)
                or not text_answer.strip()
                or len(text_answer) > 2000
                or selected
            ):
                raise DomainError("INVALID_OPTION", "Введите текст ответа")
        elif not selected or not selected.issubset(valid_option_ids):
            raise DomainError("INVALID_OPTION", "Выбран неизвестный вариант ответа")
        if (
            question.question_type != "text"
            and not question.allow_multiple_answers
            and len(selected) != 1
        ):
            raise DomainError("INVALID_OPTION", "Нужно выбрать ровно один вариант")
        response_ms = max(
            0, int((current - (self.state_started_at or current)).total_seconds() * 1000)
        )
        if question.question_type == "text":
            correct_text = next(option.text for option in question.options if option.is_correct)
            is_correct = text_answer.strip().casefold() == correct_text.strip().casefold()
        else:
            is_correct = selected == question.correct_option_ids
        points = calculate_points(
            is_correct=is_correct,
            base_score=question.base_score,
            response_ms=response_ms,
            time_limit_seconds=question.time_limit_seconds,
        )
        record = AnswerRecord(
            player_id=player_id,
            question_id=question_id,
            selected_option_ids=selected,
            response_ms=response_ms,
            is_correct=is_correct,
            awarded_points=points,
            submitted_at=current,
        )
        self.answers[key] = record
        player.score += points
        player.answered_questions += 1
        player.correct_answers += int(is_correct)
        events.extend(
            [
                self._event(
                    "player.answer.accepted",
                    {
                        "question_id": str(question_id),
                        "selected_option_ids": [str(value) for value in sorted(selected, key=str)],
                        "accepted_at": current.isoformat(),
                        "answer_status": "SUBMITTED",
                    },
                    target_role="PLAYER",
                    target_player_id=player_id,
                ),
                self._event(
                    "question.answer.progress",
                    {
                        "question_id": str(question_id),
                        "answered_count": self._answered_count(question_id),
                        "eligible_player_count": len(self.expected_player_ids),
                    },
                    target_role="HOST",
                ),
            ]
        )
        if self._answered_count(question_id) >= len(self.expected_player_ids):
            events.extend(self._enter_reveal(current))
        self.processed_commands[command_id] = tuple(events)
        return events

    def snapshot(
        self, *, role: str, player_id: UUID | None, now: datetime | None = None
    ) -> dict[str, Any]:
        current = now or utc_now()
        self._expire(current)
        payload: dict[str, Any] = {
            "state": self.state.value,
            "state_version": self.state_version,
            "pin_code": self.pin_code,
            "question_position": self.current_question.position if self.current_question else None,
            "question_count": len(self.quiz.questions),
            "deadline_at": self.state_deadline_at.isoformat() if self.state_deadline_at else None,
            "players_count": len(
                [p for p in self.players.values() if p.status is not PlayerStatus.KICKED]
            ),
        }
        if role == "HOST":
            payload["players"] = [
                {
                    "player_id": str(player.id),
                    "nickname": player.nickname,
                    "status": player.status.value,
                }
                for player in self.players.values()
                if player.status is not PlayerStatus.KICKED
            ]
        if self.current_question:
            payload["current_question"] = self._question_payload(
                self.current_question,
                include_answers=role == "HOST"
                or self.state in {GameState.ANSWER_REVEAL, GameState.FINISHED},
            )
        if role == "PLAYER" and player_id is not None:
            player = self._player(player_id)
            current_answer = (
                self.answers.get((player.id, self.current_question.id))
                if self.current_question
                else None
            )
            payload["self"] = {
                "player_id": str(player.id),
                "nickname": player.nickname,
                "score": player.score,
                "rank": self._rank(player.id),
                "answer_status": "SUBMITTED" if current_answer else "NOT_ANSWERED",
            }
        return payload

    def expire(self, *, now: datetime | None = None) -> list[GameEvent]:
        return self._expire(now or utc_now())

    def project_event(
        self, event: GameEvent, *, role: str, player_id: UUID | None
    ) -> dict[str, Any] | None:
        if event.target_role and event.target_role != role:
            return None
        if event.target_player_id and event.target_player_id != player_id:
            return None
        payload = event.payload
        if event.event == "answer.reveal.started" and role == "PLAYER":
            result = next(
                (item for item in payload["results"] if item["player_id"] == str(player_id)), None
            )
            return {
                **payload,
                "results": [result] if result else [],
                **(result or {}),
                "rank": self._rank(player_id),
            }
        if event.event == "leaderboard.updated" and role == "PLAYER":
            self_data = (
                {"rank": self._rank(player_id), "score": self._player(player_id).score}
                if player_id
                else None
            )
            return {"top": payload["top"], "self": self_data}
        if event.event == "game.finished" and role == "PLAYER":
            return {
                "podium": payload["podium"],
                "self": next(
                    (item for item in payload["ranking"] if item["player_id"] == str(player_id)),
                    None,
                ),
            }
        return payload

    @property
    def current_question(self) -> Question | None:
        if self.current_question_index is None:
            return None
        return self.quiz.questions[self.current_question_index]

    def _enter_active(self, now: datetime) -> list[GameEvent]:
        question = self.current_question
        if question is None:
            raise DomainError("INTERNAL_ERROR", "Не найден текущий вопрос")
        return self._enter_state(GameState.QUESTION_ACTIVE, now, question.time_limit_seconds) + [
            self._event(
                "question.active.started",
                {
                    "question": self._question_payload(question, include_answers=False),
                    "started_at": now.isoformat(),
                    "deadline_at": self.state_deadline_at.isoformat()
                    if self.state_deadline_at
                    else None,
                },
            )
        ]

    def _enter_reveal(self, now: datetime) -> list[GameEvent]:
        question = self.current_question
        if question is None:
            raise DomainError("INTERNAL_ERROR", "Не найден текущий вопрос")
        events = self._enter_state(
            GameState.ANSWER_REVEAL, now, self.quiz.answer_reveal_duration_seconds
        )
        events.append(self._event("answer.reveal.started", self._reveal_payload(question)))
        return events

    def _enter_state(
        self, state: GameState, now: datetime, duration_seconds: int | None
    ) -> list[GameEvent]:
        previous_state = self.state
        self.state = state
        self.state_version += 1
        self.state_started_at = now
        self.state_deadline_at = (
            now + timedelta(seconds=duration_seconds) if duration_seconds else None
        )
        return [
            self._event(
                "game.state.changed",
                {
                    "from": previous_state.value,
                    "to": state.value,
                    "deadline_at": self.state_deadline_at.isoformat()
                    if self.state_deadline_at
                    else None,
                },
            )
        ]

    def _expire(self, now: datetime) -> list[GameEvent]:
        events: list[GameEvent] = []
        if self.state_deadline_at is None or now < self.state_deadline_at:
            return events
        if self.state is GameState.QUESTION_INTRO:
            events.extend(self._enter_active(now))
        elif self.state is GameState.QUESTION_ACTIVE:
            events.extend(self._enter_reveal(now))
        elif self.state is GameState.ANSWER_REVEAL:
            events.extend(
                self._enter_state(
                    GameState.LEADERBOARD, now, self.quiz.leaderboard_duration_seconds
                )
            )
            events.append(self._event("leaderboard.updated", self._leaderboard_payload()))
        elif self.state is GameState.LEADERBOARD:
            self.state_deadline_at = None
            events.extend(self.advance(expected_state_version=self.state_version, now=now))
        return events

    def _expect_version(self, expected: int) -> None:
        if expected != self.state_version:
            raise DomainError("STALE_STATE", "Состояние игры уже изменилось", retryable=True)

    def _player(self, player_id: UUID | None) -> Player:
        if player_id is None or player_id not in self.players:
            raise DomainError("UNAUTHORIZED", "Игрок не найден")
        return self.players[player_id]

    def _answered_count(self, question_id: UUID) -> int:
        return sum(
            (player_id, question_id) in self.answers for player_id in self.expected_player_ids
        )

    def _rank(self, player_id: UUID | None) -> int | None:
        if player_id is None or player_id not in self.players:
            return None
        ordered = sorted(self.players.values(), key=lambda p: (-p.score, p.joined_at, str(p.id)))
        return next(
            index for index, player in enumerate(ordered, start=1) if player.id == player_id
        )

    def _leaderboard_payload(self) -> dict[str, Any]:
        ordered = sorted(self.players.values(), key=lambda p: (-p.score, p.joined_at, str(p.id)))
        return {
            "top": [
                {
                    "rank": index,
                    "player_id": str(player.id),
                    "nickname": player.nickname,
                    "score": player.score,
                }
                for index, player in enumerate(ordered[:5], start=1)
            ]
        }

    def _finished_payload(self) -> dict[str, Any]:
        ordered = sorted(self.players.values(), key=lambda p: (-p.score, p.joined_at, str(p.id)))
        ranking = [
            {
                "rank": index,
                "player_id": str(player.id),
                "nickname": player.nickname,
                "score": player.score,
                "correct_answers": player.correct_answers,
            }
            for index, player in enumerate(ordered, start=1)
        ]
        return {
            "podium": ranking[:3],
            "ranking": ranking,
            "export_url": f"/api/v1/sessions/{self.id}/results.csv",
        }

    def _reveal_payload(self, question: Question) -> dict[str, Any]:
        statistics = []
        for option in question.options:
            selected_count = sum(
                option.id in record.selected_option_ids
                for (player_id, question_id), record in self.answers.items()
                if question_id == question.id and player_id in self.expected_player_ids
            )
            statistics.append({"option_id": str(option.id), "selected_count": selected_count})
        results = [
            {
                "player_id": str(player.id),
                "correct": self.answers.get((player.id, question.id)).is_correct
                if (player.id, question.id) in self.answers
                else False,
                "points": self.answers.get((player.id, question.id)).awarded_points
                if (player.id, question.id) in self.answers
                else 0,
            }
            for player in self.players.values()
            if player.id in self.expected_player_ids
        ]
        return {
            "question_id": str(question.id),
            "correct_text": (
                next((option.text for option in question.options if option.is_correct), None)
                if question.question_type == "text"
                else None
            ),
            "correct_option_ids": [
                str(value) for value in sorted(question.correct_option_ids, key=str)
            ],
            "explanation": question.explanation,
            "statistics": statistics,
            "results": results,
            "deadline_at": self.state_deadline_at.isoformat() if self.state_deadline_at else None,
        }

    def _question_payload(self, question: Question, *, include_answers: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "id": str(question.id),
            "position": question.position,
            "prompt": question.prompt,
            "question_type": question.question_type,
            "media_url": question.media_url,
            "time_limit_seconds": question.time_limit_seconds,
            "allow_multiple_answers": question.allow_multiple_answers,
            "options": [
                {"id": str(option.id), "position": option.position, "text": option.text}
                for option in (question.options if question.question_type != "text" else ())
            ],
        }
        if include_answers:
            payload["correct_option_ids"] = [
                str(value) for value in sorted(question.correct_option_ids, key=str)
            ]
            payload["explanation"] = question.explanation
        return payload

    def _event(
        self,
        event: str,
        payload: dict[str, Any],
        *,
        target_role: str | None = None,
        target_player_id: UUID | None = None,
    ) -> GameEvent:
        self.event_sequence += 1
        return GameEvent(
            event=event,
            payload=payload,
            sequence=self.event_sequence,
            state_version=self.state_version,
            target_role=target_role,
            target_player_id=target_player_id,
        )
