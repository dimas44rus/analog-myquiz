from __future__ import annotations

import json
import os
import sqlite3
from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.db.models import Question, Quiz
from app.db.seed import SEED_QUIZZES

DATABASE_PATH = Path(os.getenv("SQLITE_PATH", Path(__file__).resolve().parents[2] / "myquiz.db"))
LEGACY_DATABASE_PATH = Path(__file__).resolve().parents[3] / "analog_myquiz.db"


def _connection() -> sqlite3.Connection:
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def _create_schema(db: sqlite3.Connection) -> None:
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS quizzes (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL DEFAULT '',
            category TEXT NOT NULL DEFAULT 'Общее', color TEXT NOT NULL DEFAULT '#6654d9',
            is_system INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, cover_emoji TEXT NOT NULL DEFAULT '🎯'
        );
        CREATE TABLE IF NOT EXISTS questions (
            id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
            order_index INTEGER NOT NULL, text TEXT NOT NULL, options_json TEXT NOT NULL,
            correct_index INTEGER NOT NULL, explanation TEXT NOT NULL DEFAULT '', time_limit INTEGER NOT NULL DEFAULT 30,
            max_points INTEGER NOT NULL DEFAULT 1000
        );
        CREATE TABLE IF NOT EXISTS game_sessions (
            id TEXT PRIMARY KEY, quiz_id TEXT NOT NULL REFERENCES quizzes(id) ON DELETE SET NULL,
            pin_code TEXT NOT NULL, played_at TEXT NOT NULL, players_count INTEGER NOT NULL DEFAULT 0,
            winner_name TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_questions_quiz_order ON questions(quiz_id, order_index);
        CREATE TABLE IF NOT EXISTS users (id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS auth_sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id), expires_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS revoked_jwts (jti TEXT PRIMARY KEY, expires_at INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS quiz_owners (quiz_id TEXT PRIMARY KEY REFERENCES quizzes(id) ON DELETE CASCADE, user_id TEXT NOT NULL REFERENCES users(id));
        CREATE TABLE IF NOT EXISTS player_games (
            player_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, user_id TEXT NOT NULL REFERENCES users(id),
            quiz_title TEXT NOT NULL, nickname TEXT NOT NULL, played_at TEXT, score INTEGER, rank INTEGER
        );
        """
    )
    if not any(col[1] == "question_type" for col in db.execute("PRAGMA table_info(questions)")):
        db.execute("ALTER TABLE questions ADD COLUMN question_type TEXT NOT NULL DEFAULT 'choice'")
    if not any(col[1] == "max_points" for col in db.execute("PRAGMA table_info(questions)")):
        db.execute("ALTER TABLE questions ADD COLUMN max_points INTEGER NOT NULL DEFAULT 1000")
    session_columns = db.execute("PRAGMA table_info(game_sessions)").fetchall()
    quiz_id_column = next((column for column in session_columns if column[1] == "quiz_id"), None)
    if quiz_id_column is not None and quiz_id_column[3]:
        db.execute("ALTER TABLE game_sessions RENAME TO game_sessions_legacy")
        db.execute("""CREATE TABLE game_sessions (
            id TEXT PRIMARY KEY, quiz_id TEXT REFERENCES quizzes(id) ON DELETE SET NULL,
            pin_code TEXT NOT NULL, played_at TEXT NOT NULL, players_count INTEGER NOT NULL DEFAULT 0,
            winner_name TEXT
        )""")
        db.execute(
            "INSERT INTO game_sessions SELECT id, quiz_id, pin_code, played_at, players_count, winner_name FROM game_sessions_legacy"
        )
        db.execute("DROP TABLE game_sessions_legacy")
    db.execute(
        "CREATE TABLE IF NOT EXISTS game_owners (session_id TEXT PRIMARY KEY REFERENCES game_sessions(id) ON DELETE CASCADE, user_id TEXT NOT NULL REFERENCES users(id), quiz_title TEXT NOT NULL, finished INTEGER NOT NULL DEFAULT 0)"
    )


def _copy_legacy(db: sqlite3.Connection) -> None:
    if (
        not LEGACY_DATABASE_PATH.exists()
        or DATABASE_PATH.resolve() == LEGACY_DATABASE_PATH.resolve()
    ):
        return
    legacy = sqlite3.connect(LEGACY_DATABASE_PATH)
    legacy.row_factory = sqlite3.Row
    try:
        rows = legacy.execute("SELECT * FROM quizzes").fetchall()
        for row in rows:
            db.execute(
                "INSERT OR IGNORE INTO quizzes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["title"],
                    row["description"],
                    row["category"],
                    row["cover_color"],
                    0,
                    row["created_at"],
                    row["cover_emoji"],
                ),
            )
            questions = legacy.execute(
                "SELECT * FROM questions WHERE quiz_id = ? ORDER BY order_index", (row["id"],)
            ).fetchall()
            for question in questions:
                db.execute(
                    "INSERT OR IGNORE INTO questions (id, quiz_id, order_index, text, options_json, correct_index, explanation, time_limit) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        question["id"],
                        question["quiz_id"],
                        question["order_index"],
                        question["text"],
                        question["options_json"],
                        question["correct_option_index"],
                        question["explanation"],
                        question["time_limit"],
                    ),
                )
    finally:
        legacy.close()


def init_database() -> None:
    with _connection() as db:
        _create_schema(db)
        _copy_legacy(db)
        for quiz in SEED_QUIZZES:
            db.execute("UPDATE quizzes SET is_system = 1 WHERE title = ?", (quiz["title"],))
        if db.execute("SELECT 1 FROM quizzes LIMIT 1").fetchone() is None:
            for quiz in SEED_QUIZZES:
                quiz_id = str(uuid4())
                now = datetime.now(UTC).isoformat()
                db.execute(
                    "INSERT INTO quizzes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        quiz_id,
                        quiz["title"],
                        quiz["description"],
                        quiz["category"],
                        quiz["cover_color"],
                        1,
                        now,
                        quiz["cover_emoji"],
                    ),
                )
                for index, question in enumerate(quiz["questions"], start=1):
                    text, options, correct_index, explanation, time_limit = question
                    db.execute(
                        "INSERT INTO questions (id, quiz_id, order_index, text, options_json, correct_index, explanation, time_limit) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            str(uuid4()),
                            quiz_id,
                            index,
                            text,
                            json.dumps(options, ensure_ascii=False),
                            correct_index,
                            explanation,
                            time_limit,
                        ),
                    )


def _to_quiz(row: sqlite3.Row, questions: list[sqlite3.Row]) -> Quiz:
    return Quiz(
        id=row["id"],
        title=row["title"],
        description=row["description"],
        category=row["category"],
        color=row["color"],
        is_system=bool(row["is_system"]),
        created_at=datetime.fromisoformat(row["created_at"]),
        cover_emoji=row["cover_emoji"],
        questions=[
            Question(
                id=q["id"],
                quiz_id=q["quiz_id"],
                order_index=q["order_index"],
                text=q["text"],
                options_json=json.loads(q["options_json"]),
                correct_option_index=q["correct_index"],
                explanation=q["explanation"],
                time_limit=q["time_limit"],
                max_points=q["max_points"],
                question_type=q["question_type"],
            )
            for q in questions
        ],
    )


def list_quizzes(user_id: str) -> list[Quiz]:
    with _connection() as db:
        rows = db.execute(
            "SELECT * FROM quizzes WHERE is_system = 1 OR id IN (SELECT quiz_id FROM quiz_owners WHERE user_id = ?) ORDER BY created_at",
            (user_id,),
        ).fetchall()
        return [
            _to_quiz(
                row,
                db.execute(
                    "SELECT * FROM questions WHERE quiz_id = ? ORDER BY order_index", (row["id"],)
                ).fetchall(),
            )
            for row in rows
        ]


def get_quiz(quiz_id: str) -> Quiz | None:
    with _connection() as db:
        row = db.execute("SELECT * FROM quizzes WHERE id = ?", (quiz_id,)).fetchone()
        return (
            None
            if row is None
            else _to_quiz(
                row,
                db.execute(
                    "SELECT * FROM questions WHERE quiz_id = ? ORDER BY order_index", (quiz_id,)
                ).fetchall(),
            )
        )


def create_quiz(
    title: str,
    description: str,
    cover_emoji: str,
    color: str,
    category: str,
    questions: list[dict],
    user_id: str,
) -> Quiz:
    quiz_id = str(uuid4())
    with _connection() as db:
        db.execute(
            "INSERT INTO quizzes VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                quiz_id,
                title,
                description,
                category,
                color,
                0,
                datetime.now(UTC).isoformat(),
                cover_emoji,
            ),
        )
        db.execute("INSERT INTO quiz_owners VALUES (?, ?)", (quiz_id, user_id))
        for index, question in enumerate(questions, start=1):
            db.execute(
                "INSERT INTO questions (id, quiz_id, order_index, text, options_json, correct_index, explanation, time_limit, max_points, question_type) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid4()),
                    quiz_id,
                    index,
                    question["text"],
                    json.dumps(question["options"], ensure_ascii=False),
                    question["correct_option_index"],
                    question["explanation"],
                    question["time_limit"],
                    question.get("max_points", 1000),
                    question["question_type"],
                ),
            )
    return get_quiz(quiz_id)


def delete_quiz(quiz_id: str, user_id: str) -> bool:
    with _connection() as db:
        cursor = db.execute(
            "DELETE FROM quizzes WHERE id = ? AND is_system = 0 AND id IN (SELECT quiz_id FROM quiz_owners WHERE user_id = ?)",
            (quiz_id, user_id),
        )
        return cursor.rowcount > 0


def create_game_session(
    session_id: str, quiz_id: str, pin_code: str, user_id: str, title: str
) -> None:
    with _connection() as db:
        db.execute(
            "INSERT OR REPLACE INTO game_sessions (id, quiz_id, pin_code, played_at, players_count, winner_name) VALUES (?, ?, ?, ?, 0, NULL)",
            (session_id, quiz_id, pin_code, datetime.now(UTC).isoformat()),
        )
        db.execute(
            "INSERT INTO game_owners (session_id, user_id, quiz_title) VALUES (?, ?, ?)",
            (session_id, user_id, title),
        )


def finish_game_session(
    session_id: str, players_count: int, winner_name: str | None, ranking: list[dict] | None = None
) -> None:
    with _connection() as db:
        db.execute(
            "UPDATE game_sessions SET players_count = ?, winner_name = ?, played_at = ? WHERE id = ?",
            (players_count, winner_name, datetime.now(UTC).isoformat(), session_id),
        )
        db.execute("UPDATE game_owners SET finished = 1 WHERE session_id = ?", (session_id,))
        for player in ranking or []:
            db.execute(
                "UPDATE player_games SET played_at = ?, score = ?, rank = ? WHERE session_id = ? AND player_id = ? AND played_at IS NULL",
                (
                    datetime.now(UTC).isoformat(),
                    player["score"],
                    player["rank"],
                    session_id,
                    player["player_id"],
                ),
            )


def record_participation(
    session_id: str, player_id: str, user_id: str, title: str, nickname: str
) -> None:
    with _connection() as db:
        db.execute(
            "INSERT INTO player_games (session_id, player_id, user_id, quiz_title, nickname) VALUES (?, ?, ?, ?, ?)",
            (session_id, player_id, user_id, title, nickname),
        )


def player_history(user_id: str) -> list[dict]:
    with _connection() as db:
        rows = db.execute(
            "SELECT session_id, quiz_title, nickname, played_at, score, rank FROM player_games WHERE user_id = ? AND played_at IS NOT NULL ORDER BY played_at DESC",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def can_access_quiz(quiz_id: str, user_id: str) -> bool:
    with _connection() as db:
        return (
            db.execute(
                "SELECT 1 FROM quizzes WHERE id = ? AND (is_system = 1 OR id IN (SELECT quiz_id FROM quiz_owners WHERE user_id = ?))",
                (quiz_id, user_id),
            ).fetchone()
            is not None
        )


def game_history(user_id: str) -> list[dict]:
    with _connection() as db:
        rows = db.execute(
            "SELECT g.id, o.quiz_title, g.played_at, g.players_count, g.winner_name FROM game_sessions g JOIN game_owners o ON o.session_id = g.id WHERE o.user_id = ? AND o.finished = 1 ORDER BY g.played_at DESC",
            (user_id,),
        ).fetchall()
        return [dict(row) for row in rows]


def get_db() -> Generator[None, None, None]:
    yield None
