from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.database import get_db
from app.db.models import Question, Quiz

router = APIRouter(prefix="/quizzes", tags=["quizzes"])


class QuizQuestionInput(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_option_index: int = Field(ge=0, le=3)
    explanation: str = Field(default="", max_length=2000)
    time_limit: int = Field(default=30, ge=5, le=300)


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
    category: str
    question_count: int
    created_at: datetime


def _summary(quiz: Quiz) -> QuizSummary:
    return QuizSummary(
        id=quiz.id,
        title=quiz.title,
        description=quiz.description,
        cover_emoji=quiz.cover_emoji,
        cover_color=quiz.cover_color,
        category=quiz.category,
        question_count=len(quiz.questions),
        created_at=quiz.created_at,
    )


@router.get("", response_model=list[QuizSummary])
def list_quizzes(db: Session = Depends(get_db)) -> list[QuizSummary]:
    quizzes = db.scalars(select(Quiz).options(selectinload(Quiz.questions)).order_by(Quiz.created_at)).all()
    return [_summary(quiz) for quiz in quizzes]


@router.post("", response_model=QuizSummary, status_code=status.HTTP_201_CREATED)
def create_quiz(request: CreateQuizRequest, db: Session = Depends(get_db)) -> QuizSummary:
    quiz = Quiz(
        title=request.title,
        description=request.description,
        cover_emoji=request.cover_emoji,
        cover_color=request.cover_color,
        category=request.category,
        questions=[
            Question(
                order_index=index,
                text=question.text,
                options_json=question.options,
                correct_option_index=question.correct_option_index,
                explanation=question.explanation,
                time_limit=question.time_limit,
            )
            for index, question in enumerate(request.questions, start=1)
        ],
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)
    return _summary(quiz)


@router.get("/{quiz_id}", response_model=QuizSummary)
def get_quiz(quiz_id: str, db: Session = Depends(get_db)) -> QuizSummary:
    quiz = db.scalar(select(Quiz).where(Quiz.id == quiz_id).options(selectinload(Quiz.questions)))
    if quiz is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Квиз не найден")
    return _summary(quiz)
