from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from app.game.domain import (
    AnswerOption,
    DomainError,
    GameSession,
    GameState,
    Question,
    Quiz,
    calculate_points,
)


def make_quiz(*, intro_enabled: bool = False) -> Quiz:
    options = tuple(
        AnswerOption(id=uuid4(), position=index, text=f"Option {index}", is_correct=index == 1)
        for index in range(1, 5)
    )
    question = Question(
        id=uuid4(),
        position=1,
        prompt="Which option is correct?",
        options=options,
        explanation="The first option is correct.",
        time_limit_seconds=30,
        base_score=1000,
        allow_multiple_answers=False,
    )
    return Quiz(id=uuid4(), title="Test quiz", questions=(question,), intro_enabled=intro_enabled)


@pytest.mark.parametrize(("answer", "correct"), [("  oPTION 1  ", True), ("wrong", False)])
def test_text_answer_hidden_and_checked(answer, correct):
    quiz = make_quiz()
    question = replace(quiz.questions[0], question_type="text")
    session = GameSession(quiz=replace(quiz, questions=(question,)), pin_code="123456")
    player = session.add_player("Alice", "token")
    events = session.start(expected_state_version=0)
    active = next(event for event in events if event.event == "question.active.started")
    assert active.payload["question"]["options"] == []
    assert "Option 1" not in str(active.payload)
    events = session.submit_answer(
        player_id=player.id,
        question_id=question.id,
        selected_option_ids=[],
        text_answer=answer,
        command_id="1",
    )
    reveal = next(event for event in events if event.event == "answer.reveal.started")
    projected = session.project_event(reveal, role="PLAYER", player_id=player.id)
    assert projected["correct"] is correct
    assert projected["correct_text"] == "Option 1"


def test_speed_scoring_is_bounded_and_decreases_with_time() -> None:
    fast = calculate_points(is_correct=True, base_score=2400, response_ms=0, time_limit_seconds=30)
    slow = calculate_points(
        is_correct=True, base_score=2400, response_ms=30_000, time_limit_seconds=30
    )
    late = calculate_points(
        is_correct=True, base_score=2400, response_ms=60_000, time_limit_seconds=30
    )

    assert fast == 2400
    assert slow == 1200
    assert late == 1200


def test_session_transitions_and_hides_correct_answer_until_reveal() -> None:
    started = datetime(2026, 12, 1, tzinfo=UTC)
    session = GameSession(quiz=make_quiz(), pin_code="123456")
    player = session.add_player("Alice", "reconnect", now=started)

    events = session.start(expected_state_version=0, now=started)
    assert session.state is GameState.QUESTION_ACTIVE
    active = next(event for event in events if event.event == "question.active.started")
    assert "correct_option_ids" not in active.payload["question"]

    answer_events = session.submit_answer(
        player_id=player.id,
        question_id=session.quiz.questions[0].id,
        selected_option_ids=[session.quiz.questions[0].options[0].id],
        command_id="answer-1",
        now=started + timedelta(seconds=2),
    )
    assert session.state is GameState.ANSWER_REVEAL
    reveal = next(event for event in answer_events if event.event == "answer.reveal.started")
    assert reveal.payload["correct_option_ids"] == [str(session.quiz.questions[0].options[0].id)]


def test_duplicate_command_does_not_add_score_twice() -> None:
    started = datetime(2026, 12, 1, tzinfo=UTC)
    session = GameSession(quiz=make_quiz(), pin_code="123456")
    player = session.add_player("Alice", "reconnect", now=started)
    session.start(expected_state_version=0, now=started)
    question = session.quiz.questions[0]
    first = session.submit_answer(
        player_id=player.id,
        question_id=question.id,
        selected_option_ids=[question.options[0].id],
        command_id="same-command",
        now=started + timedelta(seconds=1),
    )
    second = session.submit_answer(
        player_id=player.id,
        question_id=question.id,
        selected_option_ids=[question.options[0].id],
        command_id="same-command",
        now=started + timedelta(seconds=2),
    )

    assert [event.event for event in second] == [event.event for event in first]
    assert player.score == 983
    assert player.answered_questions == 1


def test_stale_state_is_rejected() -> None:
    session = GameSession(quiz=make_quiz(), pin_code="123456")
    session.add_player("Alice", "reconnect")
    session.start(expected_state_version=0)

    with pytest.raises(DomainError, match="Состояние игры уже изменилось"):
        session.advance(expected_state_version=0)
