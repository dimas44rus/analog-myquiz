from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OptionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(min_length=1, max_length=500)
    is_correct: bool = False


class QuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prompt: str = Field(min_length=1, max_length=2000)
    options: list[OptionInput] = Field(min_length=4, max_length=4)
    explanation: str | None = Field(default=None, max_length=2000)
    time_limit_seconds: int = Field(default=30, ge=5, le=300)
    base_score: int = Field(default=1000, ge=1, le=100000)
    allow_multiple_answers: bool = False
    media_url: str | None = Field(default=None, max_length=2000)

    @field_validator("options")
    @classmethod
    def validate_options(cls, value: list[OptionInput]) -> list[OptionInput]:
        if len(value) != 4:
            raise ValueError("Exactly four options are required")
        correct_count = sum(option.is_correct for option in value)
        if correct_count == 0:
            raise ValueError("At least one correct option is required")
        return value


class CreateSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=160)
    questions: list[QuestionInput] = Field(min_length=1, max_length=100)
    intro_enabled: bool = True
    intro_duration_seconds: int = Field(default=3, ge=0, le=30)
    answer_reveal_duration_seconds: int = Field(default=8, ge=1, le=120)
    leaderboard_duration_seconds: int = Field(default=8, ge=1, le=120)


class CreateSessionResponse(BaseModel):
    session_id: UUID
    pin_code: str
    host_token: str
    websocket_path: str


class JoinSessionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pin_code: str = Field(pattern=r"^\d{6}$")
    nickname: str = Field(min_length=2, max_length=32)


class JoinSessionResponse(BaseModel):
    session_id: UUID
    player_id: UUID
    nickname: str
    reconnect_token: str
    websocket_path: str
