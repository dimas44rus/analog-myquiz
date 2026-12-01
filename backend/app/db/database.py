from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from app.db.models import Question, Quiz
from app.db.seed import SEED_QUIZZES

DATABASE_PATH = Path(os.getenv("SQLITE_PATH", "analog_myquiz.db"))


def _connection() -> sqlite3.Connection:
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_database() -> None:
    with _connection() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS quizzes (
                id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
                cover_emoji TEXT NOT NULL, cover_color TEXT NOT NULL,
                category TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS questions (
                id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
                order_index INTEGER NOT NULL, text TEXT NOT NULL, options_json TEXT NOT NULL,
                correct_option_index INTEGER NOT NULL, explanation TEXT NOT NULL, time_limit INTEGER NOT NULL
            );
            """
        )
        if db.execute("SELECT 1 FROM quizzes LIMIT 1").fetchone() is None:
            for quiz in SEED_QUIZZES:
                quiz_id = str(uuid4())
                now = datetime.now(timezone.utc).isoformat()
                db.execute("INSERT INTO quizzes VALUES (?, ?, ?, ?, ?, ?, ?)", (quiz_id, quiz["title"], quiz["description"], quiz["cover_emoji"], quiz["cover_color"], quiz["category"], now))
                for index, question in enumerate(quiz["questions"], start=1):
                    text, options, correct_index, explanation, time_limit = question
                    db.execute("INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(uuid4()), quiz_id, index, text, json.dumps(options, ensure_ascii=False), correct_index, explanation, time_limit))


def _to_quiz(row: sqlite3.Row, questions: list[sqlite3.Row]) -> Quiz:
    return Quiz(id=row["id"], title=row["title"], description=row["description"], cover_emoji=row["cover_emoji"], cover_color=row["cover_color"], category=row["category"], created_at=datetime.fromisoformat(row["created_at"]), questions=[Question(id=q["id"], quiz_id=q["quiz_id"], order_index=q["order_index"], text=q["text"], options_json=json.loads(q["options_json"]), correct_option_index=q["correct_option_index"], explanation=q["explanation"], time_limit=q["time_limit"]) for q in questions])


def list_quizzes() -> list[Quiz]:
    with _connection() as db:
        rows = db.execute("SELECT * FROM quizzes ORDER BY created_at").fetchall()
        return [_to_quiz(row, db.execute("SELECT * FROM questions WHERE quiz_id = ? ORDER BY order_index", (row["id"],)).fetchall()) for row in rows]


def get_quiz(quiz_id: str) -> Quiz | None:
    with _connection() as db:
        row = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
        if row is None:
            return None
        return _to_quiz(row, db.execute("SELECT * FROM questions WHERE quiz_id = ? ORDER BY order_index", (quiz_id,)).fetchall())


def create_quiz(title: str, description: str, cover_emoji: str, cover_color: str, category: str, questions: list[dict]) -> Quiz:
    quiz_id = str(uuid4())
    created_at = datetime.now(timezone.utc)
    with _connection() as db:
        db.execute("INSERT INTO quizzes VALUES (?, ?, ?, ?, ?, ?, ?)", (quiz_id, title, description, cover_emoji, cover_color, category, created_at.isoformat()))
        for index, question in enumerate(questions, start=1):
            db.execute("INSERT INTO questions VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (str(uuid4()), quiz_id, index, question["text"], json.dumps(question["options"]), question["correct_option_index"], question["explanation"], question["time_limit"]))
    return get_quiz(quiz_id)


def get_db() -> Generator[None, None, None]:
    yield None
