-- PostgreSQL schema for the MVP.
-- Questions are copied into session_questions when a game starts so that CMS edits
-- cannot change an active session.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TYPE organizer_status AS ENUM ('ACTIVE', 'BLOCKED');
CREATE TYPE quiz_status AS ENUM ('DRAFT', 'PUBLISHED', 'ARCHIVED');
CREATE TYPE game_state AS ENUM (
    'LOBBY',
    'QUESTION_INTRO',
    'QUESTION_ACTIVE',
    'ANSWER_REVEAL',
    'LEADERBOARD',
    'FINISHED'
);
CREATE TYPE player_status AS ENUM ('CONNECTED', 'DISCONNECTED', 'FINISHED', 'KICKED');
CREATE TYPE leaderboard_kind AS ENUM ('INTERMEDIATE', 'FINAL');

CREATE TABLE organizers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email VARCHAR(320) NOT NULL,
    email_normalized VARCHAR(320) NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    display_name VARCHAR(80) NOT NULL,
    status organizer_status NOT NULL DEFAULT 'ACTIVE',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX organizers_email_unique ON organizers (lower(email));

CREATE TABLE quizzes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    organizer_id UUID NOT NULL REFERENCES organizers(id) ON DELETE CASCADE,
    title VARCHAR(160) NOT NULL,
    description TEXT,
    cover_media_url TEXT,
    status quiz_status NOT NULL DEFAULT 'DRAFT',
    intro_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    intro_duration_seconds SMALLINT NOT NULL DEFAULT 3
        CHECK (intro_duration_seconds BETWEEN 0 AND 30),
    default_question_time_limit_seconds SMALLINT NOT NULL DEFAULT 30
        CHECK (default_question_time_limit_seconds BETWEEN 5 AND 300),
    answer_reveal_duration_seconds SMALLINT NOT NULL DEFAULT 8
        CHECK (answer_reveal_duration_seconds BETWEEN 1 AND 120),
    leaderboard_duration_seconds SMALLINT NOT NULL DEFAULT 8
        CHECK (leaderboard_duration_seconds BETWEEN 1 AND 120),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX quizzes_organizer_status_idx ON quizzes (organizer_id, status);

CREATE TABLE quiz_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    quiz_id UUID NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    position SMALLINT NOT NULL CHECK (position > 0),
    prompt TEXT NOT NULL,
    media_url TEXT,
    media_alt_text VARCHAR(300),
    explanation TEXT,
    allow_multiple_answers BOOLEAN NOT NULL DEFAULT FALSE,
    time_limit_seconds SMALLINT NOT NULL
        CHECK (time_limit_seconds BETWEEN 5 AND 300),
    base_score INTEGER NOT NULL CHECK (base_score BETWEEN 1 AND 100000),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (quiz_id, position)
);

CREATE INDEX quiz_questions_quiz_position_idx ON quiz_questions (quiz_id, position);

CREATE TABLE question_options (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    question_id UUID NOT NULL REFERENCES quiz_questions(id) ON DELETE CASCADE,
    position SMALLINT NOT NULL CHECK (position BETWEEN 1 AND 4),
    option_text TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (question_id, position),
    UNIQUE (question_id, id)
);

CREATE INDEX question_options_question_idx ON question_options (question_id, position);

CREATE TABLE quiz_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    quiz_id UUID NOT NULL REFERENCES quizzes(id) ON DELETE RESTRICT,
    organizer_id UUID NOT NULL REFERENCES organizers(id) ON DELETE RESTRICT,
    pin_code CHAR(6) NOT NULL CHECK (pin_code ~ '^[0-9]{6}$'),
    state game_state NOT NULL DEFAULT 'LOBBY',
    state_version BIGINT NOT NULL DEFAULT 0 CHECK (state_version >= 0),
    current_question_position SMALLINT,
    current_question_id UUID,
    state_started_at TIMESTAMPTZ,
    state_deadline_at TIMESTAMPTZ,
    host_token_hash VARCHAR(128) NOT NULL UNIQUE,
    host_token_expires_at TIMESTAMPTZ NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (pin_code),
    CHECK (
        (state = 'LOBBY' AND current_question_position IS NULL)
        OR (state <> 'LOBBY' AND current_question_position IS NOT NULL)
    )
);

CREATE INDEX quiz_sessions_organizer_idx ON quiz_sessions (organizer_id, created_at DESC);
CREATE INDEX quiz_sessions_active_idx ON quiz_sessions (state, state_deadline_at);

CREATE TABLE session_questions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES quiz_sessions(id) ON DELETE CASCADE,
    source_question_id UUID REFERENCES quiz_questions(id) ON DELETE SET NULL,
    position SMALLINT NOT NULL CHECK (position > 0),
    prompt TEXT NOT NULL,
    media_url TEXT,
    media_alt_text VARCHAR(300),
    explanation TEXT,
    allow_multiple_answers BOOLEAN NOT NULL DEFAULT FALSE,
    time_limit_seconds SMALLINT NOT NULL CHECK (time_limit_seconds BETWEEN 5 AND 300),
    base_score INTEGER NOT NULL CHECK (base_score BETWEEN 1 AND 100000),
    UNIQUE (session_id, position),
    UNIQUE (session_id, id)
);

CREATE TABLE session_question_options (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_question_id UUID NOT NULL REFERENCES session_questions(id) ON DELETE CASCADE,
    position SMALLINT NOT NULL CHECK (position BETWEEN 1 AND 4),
    option_text TEXT NOT NULL,
    is_correct BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (session_question_id, position),
    UNIQUE (session_question_id, id)
);

CREATE INDEX session_question_options_question_idx
    ON session_question_options (session_question_id, position);

ALTER TABLE quiz_sessions
    ADD CONSTRAINT quiz_sessions_current_question_fk
    FOREIGN KEY (id, current_question_id)
    REFERENCES session_questions (session_id, id)
    DEFERRABLE INITIALLY DEFERRED;

CREATE TABLE session_players (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES quiz_sessions(id) ON DELETE CASCADE,
    nickname VARCHAR(32) NOT NULL,
    nickname_normalized VARCHAR(32) NOT NULL,
    reconnect_token_hash VARCHAR(128) NOT NULL UNIQUE,
    reconnect_token_expires_at TIMESTAMPTZ NOT NULL,
    status player_status NOT NULL DEFAULT 'CONNECTED',
    score INTEGER NOT NULL DEFAULT 0 CHECK (score >= 0),
    correct_answers INTEGER NOT NULL DEFAULT 0 CHECK (correct_answers >= 0),
    answered_questions INTEGER NOT NULL DEFAULT 0 CHECK (answered_questions >= 0),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    disconnected_at TIMESTAMPTZ,
    joined_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, nickname_normalized),
    UNIQUE (session_id, id)
);

CREATE INDEX session_players_score_idx ON session_players (session_id, score DESC, joined_at ASC);

CREATE TABLE answers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES quiz_sessions(id) ON DELETE CASCADE,
    player_id UUID NOT NULL,
    session_question_id UUID NOT NULL,
    submitted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    response_ms INTEGER NOT NULL CHECK (response_ms >= 0),
    is_correct BOOLEAN NOT NULL,
    awarded_points INTEGER NOT NULL DEFAULT 0 CHECK (awarded_points >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, player_id, session_question_id),
    FOREIGN KEY (session_id, player_id)
        REFERENCES session_players (session_id, id) ON DELETE CASCADE,
    FOREIGN KEY (session_id, session_question_id)
        REFERENCES session_questions (session_id, id) ON DELETE CASCADE
);

CREATE INDEX answers_question_idx ON answers (session_id, session_question_id);

CREATE TABLE answer_selections (
    answer_id UUID NOT NULL REFERENCES answers(id) ON DELETE CASCADE,
    session_question_id UUID NOT NULL,
    option_id UUID NOT NULL,
    PRIMARY KEY (answer_id, option_id),
    FOREIGN KEY (session_question_id, option_id)
        REFERENCES session_question_options (session_question_id, id)
        ON DELETE RESTRICT
);

CREATE TABLE session_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES quiz_sessions(id) ON DELETE CASCADE,
    sequence_no BIGINT NOT NULL CHECK (sequence_no > 0),
    event_type VARCHAR(80) NOT NULL,
    actor_player_id UUID REFERENCES session_players(id) ON DELETE SET NULL,
    idempotency_key VARCHAR(128),
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, sequence_no),
    UNIQUE (session_id, idempotency_key)
);

CREATE INDEX session_events_session_idx ON session_events (session_id, sequence_no);

CREATE TABLE leaderboard_snapshots (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES quiz_sessions(id) ON DELETE CASCADE,
    question_position SMALLINT,
    kind leaderboard_kind NOT NULL,
    rank SMALLINT NOT NULL CHECK (rank > 0),
    player_id UUID NOT NULL REFERENCES session_players(id) ON DELETE CASCADE,
    score INTEGER NOT NULL CHECK (score >= 0),
    correct_answers INTEGER NOT NULL CHECK (correct_answers >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, kind, question_position, rank)
);

CREATE INDEX leaderboard_snapshots_session_idx
    ON leaderboard_snapshots (session_id, kind, question_position, rank);

CREATE OR REPLACE FUNCTION set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$;

CREATE TRIGGER organizers_set_updated_at
    BEFORE UPDATE ON organizers
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER quizzes_set_updated_at
    BEFORE UPDATE ON quizzes
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER quiz_sessions_set_updated_at
    BEFORE UPDATE ON quiz_sessions
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();
CREATE TRIGGER session_players_set_updated_at
    BEFORE UPDATE ON session_players
    FOR EACH ROW EXECUTE FUNCTION set_updated_at();

-- Exactly four options and at least one correct option are enforced by the
-- application when a quiz is published and again when a session is snapshotted.
