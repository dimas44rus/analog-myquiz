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


@dataclass(slots=True)
class Quiz:
    id: str
    title: str
    description: str
    cover_emoji: str
    cover_color: str
    category: str
    created_at: datetime
    questions: list[Question] = field(default_factory=list)
