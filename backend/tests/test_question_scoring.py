import sqlite3

from app.db import database
from app.services.quiz_service import record_to_domain


def test_existing_questions_receive_default_max_points(tmp_path, monkeypatch):
    database_path = tmp_path / "existing.db"
    monkeypatch.setattr(database, "DATABASE_PATH", database_path)
    monkeypatch.setattr(database, "LEGACY_DATABASE_PATH", tmp_path / "missing.db")

    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE quizzes (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL DEFAULT 'Общее', color TEXT NOT NULL DEFAULT '#6654d9',
                is_system INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
                cover_emoji TEXT NOT NULL DEFAULT '🎯'
            );
            CREATE TABLE questions (
                id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
                order_index INTEGER NOT NULL, text TEXT NOT NULL, options_json TEXT NOT NULL,
                correct_index INTEGER NOT NULL, explanation TEXT NOT NULL DEFAULT '',
                time_limit INTEGER NOT NULL DEFAULT 30
            );
            INSERT INTO quizzes (id, title, created_at)
            VALUES ('00000000-0000-0000-0000-000000000001', 'Existing quiz',
                    '2026-01-01T00:00:00+00:00');
            INSERT INTO questions (id, quiz_id, order_index, text, options_json, correct_index)
            VALUES ('00000000-0000-0000-0000-000000000002',
                    '00000000-0000-0000-0000-000000000001', 1, 'Question?',
                    '["A", "B", "C", "D"]', 0);
            """
        )

    database.init_database()

    quiz = database.get_quiz("00000000-0000-0000-0000-000000000001")
    assert quiz is not None
    assert quiz.questions[0].max_points == 1000
    assert record_to_domain(quiz).questions[0].base_score == 1000
