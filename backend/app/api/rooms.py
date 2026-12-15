from __future__ import annotations

from uuid import uuid4

from app.api.auth import current_user
from app.api.quizzes import CreateQuizRequest
from app.db import database
from app.game.domain import AnswerOption, Question, Quiz
from app.game.schemas import CreateSessionResponse
from app.services.quiz_service import record_to_domain
from app.state import store
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/rooms", tags=["rooms"])


class CreateRoomRequest(BaseModel):
    quiz_id: str


@router.post("", response_model=CreateSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_room(
    request: CreateRoomRequest, user: dict = Depends(current_user)
) -> CreateSessionResponse:
    if not await run_in_threadpool(database.can_access_quiz, request.quiz_id, user["id"]):
        raise HTTPException(status_code=404, detail="Квиз не найден")
    quiz = await run_in_threadpool(database.get_quiz, request.quiz_id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Квиз не найден")
    try:
        domain_quiz = record_to_domain(quiz)
    except (ValueError, KeyError) as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
        ) from error
    session = await store.create(domain_quiz, user["id"])
    await run_in_threadpool(
        database.create_game_session,
        str(session.id),
        quiz.id,
        session.pin_code,
        user["id"],
        quiz.title,
    )
    return CreateSessionResponse(
        session_id=session.id,
        pin_code=session.pin_code,
        host_token=session.host_token,
        websocket_path=f"/api/v1/ws/sessions/{session.id}",
    )


@router.post("/guest/demo/{quiz_id}", response_model=CreateSessionResponse, status_code=201)
async def create_demo_room(
    quiz_id: str, user: dict = Depends(current_user)
) -> CreateSessionResponse:
    quiz = await run_in_threadpool(database.get_quiz, quiz_id)
    if quiz is None or not quiz.is_system:
        raise HTTPException(status_code=404, detail="Квиз не найден")
    session = await store.create(record_to_domain(quiz), user["id"])
    return CreateSessionResponse(
        session_id=session.id,
        pin_code=session.pin_code,
        host_token=session.host_token,
        websocket_path=f"/api/v1/ws/sessions/{session.id}",
    )


@router.post("/guest", response_model=CreateSessionResponse, status_code=201)
async def create_guest_room(
    request: CreateQuizRequest, user: dict = Depends(current_user)
) -> CreateSessionResponse:
    questions = tuple(
        Question(
            id=uuid4(),
            position=index,
            prompt=q.text,
            options=tuple(
                AnswerOption(
                    id=uuid4(), position=i + 1, text=text, is_correct=i == q.correct_option_index
                )
                for i, text in enumerate(q.options)
            ),
            explanation=q.explanation,
            time_limit_seconds=q.time_limit,
            base_score=q.max_points,
            allow_multiple_answers=False,
            question_type=q.question_type,
        )
        for index, q in enumerate(request.questions, start=1)
    )
    session = await store.create(
        Quiz(
            id=uuid4(),
            title=request.title,
            questions=questions,
            intro_enabled=True,
            intro_duration_seconds=3,
            answer_reveal_duration_seconds=6,
            leaderboard_duration_seconds=8,
        ),
        user["id"],
    )
    return CreateSessionResponse(
        session_id=session.id,
        pin_code=session.pin_code,
        host_token=session.host_token,
        websocket_path=f"/api/v1/ws/sessions/{session.id}",
    )
