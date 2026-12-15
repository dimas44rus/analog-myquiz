from __future__ import annotations

from uuid import UUID, uuid5

from app.db.models import Quiz as QuizRecord
from app.game.domain import AnswerOption, Question, Quiz


def record_to_domain(record: QuizRecord) -> Quiz:
    questions = tuple(
        Question(
            id=UUID(question.id),
            position=question.order_index,
            prompt=question.text,
            options=tuple(
                AnswerOption(
                    id=uuid5(UUID(question.id), f"option-{index}"),
                    position=index + 1,
                    text=option,
                    is_correct=index == question.correct_option_index,
                )
                for index, option in enumerate(question.options_json)
            ),
            explanation=question.explanation,
            time_limit_seconds=question.time_limit,
            base_score=question.max_points,
            allow_multiple_answers=False,
            question_type=question.question_type,
        )
        for question in record.questions
    )
    return Quiz(
        id=UUID(record.id),
        title=record.title,
        questions=questions,
        intro_enabled=True,
        intro_duration_seconds=3,
        answer_reveal_duration_seconds=6,
        leaderboard_duration_seconds=8,
    )
