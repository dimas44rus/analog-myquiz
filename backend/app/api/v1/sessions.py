from __future__ import annotations

from uuid import uuid4

from app.api.auth import bearer, current_user
from app.db import database
from app.game.domain import AnswerOption, DomainError, Question, Quiz
from app.game.schemas import (
    CreateSessionRequest,
    CreateSessionResponse,
    JoinSessionRequest,
    JoinSessionResponse,
)
from app.state import manager, store
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _http_error(error: DomainError) -> HTTPException:
    status_code = {
        "SESSION_NOT_FOUND": status.HTTP_404_NOT_FOUND,
        "NICKNAME_TAKEN": status.HTTP_409_CONFLICT,
        "INVALID_PAYLOAD": status.HTTP_422_UNPROCESSABLE_ENTITY,
    }.get(error.code, status.HTTP_400_BAD_REQUEST)
    return HTTPException(
        status_code=status_code, detail={"code": error.code, "message": error.message}
    )


@router.post("", response_model=CreateSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    request: CreateSessionRequest, user: dict = Depends(current_user)
) -> CreateSessionResponse:
    try:
        questions = tuple(
            Question(
                id=uuid4(),
                position=index,
                prompt=question.prompt,
                options=tuple(
                    AnswerOption(
                        id=uuid4(),
                        position=option_index,
                        text=option.text,
                        is_correct=option.is_correct,
                    )
                    for option_index, option in enumerate(question.options, start=1)
                ),
                explanation=question.explanation,
                time_limit_seconds=question.time_limit_seconds,
                base_score=question.base_score,
                allow_multiple_answers=question.allow_multiple_answers,
                media_url=question.media_url,
            )
            for index, question in enumerate(request.questions, start=1)
        )
        quiz = Quiz(
            id=uuid4(),
            title=request.title,
            questions=questions,
            intro_enabled=request.intro_enabled,
            intro_duration_seconds=request.intro_duration_seconds,
            answer_reveal_duration_seconds=request.answer_reveal_duration_seconds,
            leaderboard_duration_seconds=request.leaderboard_duration_seconds,
        )
        session = await store.create(quiz, user["id"])
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    return CreateSessionResponse(
        session_id=session.id,
        pin_code=session.pin_code,
        host_token=session.host_token,
        websocket_path=f"/api/v1/ws/sessions/{session.id}",
    )


@router.post("/join", response_model=JoinSessionResponse)
async def join_session(
    request: JoinSessionRequest, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)
) -> JoinSessionResponse:
    user = await run_in_threadpool(current_user, credentials) if credentials else None
    try:
        session, player = await store.join(request.pin_code, request.nickname)
    except DomainError as error:
        raise _http_error(error) from error
    if user:
        await run_in_threadpool(
            database.record_participation,
            str(session.id),
            str(player.id),
            user["id"],
            session.quiz.title,
            player.nickname,
        )
    await manager.broadcast(session, [session.player_joined_event(player)])
    return JoinSessionResponse(
        session_id=session.id,
        player_id=player.id,
        nickname=player.nickname,
        reconnect_token=player.reconnect_token,
        websocket_path=f"/api/v1/ws/sessions/{session.id}",
    )
