from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(slots=True)
class Question:
    id: str
    quiz_id: str
    order_index: int
    text: str
    options_json: list[str]
    correct_option_index: int
    explanation: str
    time_limit: int
    max_points: int = 1000
    question_type: str = "choice"


@dataclass(slots=True)
class Quiz:
    id: str
    title: str
    description: str
    category: str
    color: str
    is_system: bool
    created_at: datetime
    questions: list[Question] = field(default_factory=list)
    cover_emoji: str = "🎯"

    @property
    def cover_color(self) -> str:
        return self.color


@dataclass(slots=True)
class GameSessionRecord:
    id: str
    quiz_id: str
    pin_code: str
    played_at: datetime
    players_count: int
    winner_name: str | None
