from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.database import get_db
from app.db.models import Quiz
from app.game.schemas import CreateSessionResponse
from app.services.quiz_service import record_to_domain
from app.state import store

router = APIRouter(prefix="/rooms", tags=["rooms"])


class CreateRoomRequest(BaseModel):
    quiz_id: str


@router.post("", response_model=CreateSessionResponse, status_code=status.HTTP_201_CREATED)
async def create_room(request: CreateRoomRequest, db: Session = Depends(get_db)) -> CreateSessionResponse:
    quiz = db.scalar(select(Quiz).where(Quiz.id == request.quiz_id).options(selectinload(Quiz.questions)))
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Квиз не найден")
    try:
        domain_quiz = record_to_domain(quiz)
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)) from error
    session = await store.create(domain_quiz)
    return CreateSessionResponse(
        session_id=session.id,
        pin_code=session.pin_code,
        host_token=session.host_token,
        websocket_path=f"/api/v1/ws/sessions/{session.id}",
    )
