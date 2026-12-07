from __future__ import annotations

from app.api.auth import current_user
from app.db import database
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
    session = await store.create(domain_quiz)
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
