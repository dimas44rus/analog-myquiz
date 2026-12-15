from __future__ import annotations

from datetime import datetime

from app.api.auth import current_user
from app.db import database
from app.db.models import Quiz
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


class QuizQuestionInput(BaseModel):
    question_type: str = Field(default="choice", pattern="^(choice|text)$")
    text: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_option_index: int = Field(ge=0, le=3)
    explanation: str = Field(default="", max_length=2000)
    time_limit: int = Field(default=30, ge=10, le=60)
    max_points: int = Field(default=1000, ge=1, le=100000)


class CreateQuizRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    description: str = Field(default="", max_length=1000)
    cover_emoji: str = Field(default="🎯", max_length=8)
    cover_color: str = Field(default="#e65e43", max_length=24)
    category: str = Field(default="Общее", max_length=80)
    questions: list[QuizQuestionInput] = Field(min_length=1, max_length=100)


class QuizSummary(BaseModel):
    id: str
    title: str
    description: str
    cover_emoji: str
    cover_color: str
    color: str
    is_system: bool
    category: str
    question_count: int
    created_at: datetime


def _summary(quiz: Quiz) -> QuizSummary:
    return QuizSummary(
        id=quiz.id,
        title=quiz.title,
        description=quiz.description,
        cover_emoji=quiz.cover_emoji,
        cover_color=quiz.color,
        color=quiz.color,
        category=quiz.category,
        is_system=quiz.is_system,
        question_count=len(quiz.questions),
        created_at=quiz.created_at,
    )


@router.get("/demo", response_model=list[QuizSummary])
def list_demo_quizzes() -> list[QuizSummary]:
    return [_summary(quiz) for quiz in database.list_quizzes("") if quiz.is_system]


@router.get("/demo/{quiz_id}/questions")
def demo_questions(quiz_id: str) -> list[dict]:
    quiz = database.get_quiz(quiz_id)
    if quiz is None or not quiz.is_system:
        raise HTTPException(status_code=404, detail="Квиз не найден")
    return [
        {"text": question.text, "options": question.options_json} for question in quiz.questions
    ]


@router.get("", response_model=list[QuizSummary])
def list_quizzes(user: dict = Depends(current_user)) -> list[QuizSummary]:
    return [_summary(quiz) for quiz in database.list_quizzes(user["id"])]


@router.post("", response_model=QuizSummary, status_code=status.HTTP_201_CREATED)
def create_quiz(request: CreateQuizRequest, user: dict = Depends(current_user)) -> QuizSummary:
    quiz = database.create_quiz(
        request.title,
        request.description,
        request.cover_emoji,
        request.cover_color,
        request.category,
        [question.model_dump() for question in request.questions],
        user["id"],
    )
    return _summary(quiz)


@router.delete("/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_quiz(quiz_id: str, user: dict = Depends(current_user)) -> None:
    if database.get_quiz(quiz_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Квиз не найден")
    if not database.delete_quiz(quiz_id, user["id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Системные квизы нельзя удалить"
        )


@router.get("/{quiz_id}", response_model=QuizSummary)
def get_quiz(quiz_id: str, user: dict = Depends(current_user)) -> QuizSummary:
    if not database.can_access_quiz(quiz_id, user["id"]):
        raise HTTPException(status_code=404, detail="Квиз не найден")
    quiz = database.get_quiz(quiz_id)
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Квиз не найден")
    return _summary(quiz)
