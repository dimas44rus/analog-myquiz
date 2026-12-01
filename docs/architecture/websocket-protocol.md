# WebSocket Protocol v1

## Transport and authentication

WebSocket endpoint:

```text
GET /api/v1/ws/sessions/{session_id}
```

The socket is opened over `wss` in production. The first frame must be `connection.authenticate` within five seconds. The reconnect token is issued by the HTTP join/start endpoint, is stored hashed in PostgreSQL, and is never broadcast to other clients.

The server accepts two roles:

- `HOST` — organizer/projector connection; may send `host.*` commands and receives aggregate and leaderboard data for the whole room.
- `PLAYER` — mobile participant connection; may send `player.*` commands and receives only its own result plus public room data.

## Frame envelope

Every frame uses this envelope:

```json
{
  "event": "question.active.started",
  "event_id": "5b3f0b38-1f64-4df0-88ed-813aabf4b1d2",
  "session_id": "8f4f5e34-c5ef-4f93-841c-5f5b4f9bb9a2",
  "connection_id": "e7c8a3bf-d4ae-4e5d-85c4-1b0e6a0c7ef1",
  "sequence": 24,
  "state_version": 8,
  "server_time": "2026-12-01T12:00:00.000Z",
  "payload": {}
}
```

Envelope fields:

| Field | Type | Rule |
| --- | --- | --- |
| `event` | string | Stable event name from this document |
| `event_id` | UUID | Unique for one emitted frame |
| `session_id` | UUID | The game session |
| `connection_id` | UUID | Current socket connection |
| `sequence` | integer | Monotonically increasing per session; used for resync |
| `state_version` | integer | Version of the game state after the transition |
| `server_time` | RFC 3339 string | Authoritative server timestamp |
| `payload` | object | Event-specific data |

The client never calculates state transitions. It renders the latest accepted `state_version` and uses `deadline_at` plus `server_time` to render a countdown.

## Client-to-server commands

### `connection.authenticate`

| Sender | Allowed | Receives |
| --- | --- | --- |
| Host or player | First frame only | `connection.accepted` and `session.snapshot`, or `error` |

Payload:

```json
{
  "protocol_version": 1,
  "role": "PLAYER",
  "access_token": null,
  "reconnect_token": "opaque-token",
  "last_sequence": 21
}
```

`HOST` uses `access_token` or the host session token. `PLAYER` uses `reconnect_token`. A player token can restore the same `session_player` after a page refresh. Tokens are accepted only over TLS and are never written to logs.

### `connection.resync.request`

| Sender | Allowed | Receives |
| --- | --- | --- |
| Host or player | Authenticated connection | `session.snapshot` |

Payload:

```json
{
  "last_sequence": 21
}
```

The server sends the current role-filtered snapshot. If a short event history is available, it may send missed events first, but the snapshot is authoritative.

### `connection.heartbeat`

| Sender | Allowed | Receives |
| --- | --- | --- |
| Host or player | Authenticated connection | `connection.heartbeat.ack` |

Payload:

```json
{
  "client_time": "2026-12-01T12:00:02.000Z"
}
```

### `host.game.start`

| Sender | State | Receives |
| --- | --- | --- |
| Host | `LOBBY` | Host and all players receive `question.intro.started` or `question.active.started` |

Payload:

```json
{
  "expected_state_version": 0,
  "intro_enabled": true
}
```

The server snapshots the published quiz into `session_questions` before the first state transition. The command is idempotent only by `command_id` and is rejected once the state is not `LOBBY`.

### `host.game.advance`

| Sender | State | Receives |
| --- | --- | --- |
| Host | `ANSWER_REVEAL` or `LEADERBOARD` | The next state event for host and all players |

Payload:

```json
{
  "command_id": "2b4cf72d-5bea-4f4e-8c7c-86e0be83cc58",
  "expected_state_version": 11
}
```

From `ANSWER_REVEAL`, the command enters `LEADERBOARD`. From `LEADERBOARD`, it enters the next question state or terminal `FINISHED`.

### `player.answer.submit`

| Sender | State | Receives |
| --- | --- | --- |
| Player | `QUESTION_ACTIVE` | Sender receives `player.answer.accepted` or `error`; host receives progress |

Payload:

```json
{
  "command_id": "d8d7f6c0-b87c-4b78-8de8-40c6c78d4d89",
  "question_id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
  "selected_option_ids": [
    "a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1"
  ]
}
```

The server validates that the question is current, the options belong to that question, the number of selections respects `allow_multiple_answers`, and the player has not answered before. `response_ms` is calculated from the server's state start and receive timestamps. Client timestamps are not used for scoring.

### `player.session.leave`

| Sender | State | Receives |
| --- | --- | --- |
| Player | Any non-terminal state | Host receives `player.presence.changed`; the player socket closes after acknowledgement |

Payload:

```json
{
  "reason": "USER_REQUESTED"
}
```

Leaving marks the player `DISCONNECTED`; it does not delete answers or score. Reconnection remains possible until the reconnect token expires or the session is purged.

## Server-to-client events

### `connection.accepted`

Receivers: authenticated sender only.

```json
{
  "role": "PLAYER",
  "connection_id": "e7c8a3bf-d4ae-4e5d-85c4-1b0e6a0c7ef1",
  "heartbeat_interval_seconds": 15,
  "reconnect_grace_seconds": 1800
}
```

The server immediately follows this event with a role-filtered `session.snapshot`.

### `session.snapshot`

Receivers: authenticated host or player.

Common payload:

```json
{
  "state": "QUESTION_ACTIVE",
  "state_version": 8,
  "pin_code": "482193",
  "question_position": 2,
  "question_count": 10,
  "deadline_at": "2026-12-01T12:00:30.000Z",
  "players_count": 18,
  "current_question": {
    "id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
    "position": 2,
    "prompt": "...",
    "media_url": null,
    "time_limit_seconds": 30,
    "options": [
      {"id": "a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1", "position": 1, "text": "..."}
    ]
  }
}
```

Player-only additions:

```json
{
  "self": {
    "player_id": "9a5b4bb9-a45a-4f69-855b-6a9a2c1f68bb",
    "nickname": "Игрок",
    "score": 1200,
    "rank": 4,
    "answer_status": "NOT_ANSWERED"
  }
}
```

The player projection never contains `is_correct`, `correct_option_ids`, `explanation`, `answer_statistics`, or another player's answer while the state is `QUESTION_INTRO` or `QUESTION_ACTIVE`.

### `lobby.player.joined`

Receivers: host and all currently connected players.

```json
{
  "player": {
    "player_id": "9a5b4bb9-a45a-4f69-855b-6a9a2c1f68bb",
    "nickname": "Игрок",
    "joined_at": "2026-12-01T11:59:00.000Z"
  },
  "players_count": 18
}
```

### `player.presence.changed`

Receivers: host only.

```json
{
  "player_id": "9a5b4bb9-a45a-4f69-855b-6a9a2c1f68bb",
  "nickname": "Игрок",
  "status": "DISCONNECTED",
  "players_count": 18
}
```

### `question.intro.started`

Receivers: host and all players.

```json
{
  "question": {
    "id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
    "position": 2,
    "prompt": "...",
    "media_url": null,
    "options": [
      {"id": "a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1", "position": 1, "text": "..."}
    ]
  },
  "intro_duration_seconds": 3,
  "deadline_at": "2026-12-01T12:00:03.000Z"
}
```

No correct answer data is present.

### `question.active.started`

Receivers: host and all players.

```json
{
  "question": {
    "id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
    "position": 2,
    "prompt": "...",
    "media_url": null,
    "time_limit_seconds": 30,
    "allow_multiple_answers": false,
    "options": [
      {"id": "a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1", "position": 1, "text": "..."}
    ]
  },
  "started_at": "2026-12-01T12:00:03.000Z",
  "deadline_at": "2026-12-01T12:00:33.000Z"
}
```

No correct answer data is present.

### `player.answer.accepted`

Receivers: submitting player only.

```json
{
  "question_id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
  "selected_option_ids": ["a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1"],
  "accepted_at": "2026-12-01T12:00:11.350Z",
  "answer_status": "SUBMITTED"
}
```

This acknowledgement never includes correctness or points.

### `question.answer.progress`

Receivers: host only.

```json
{
  "question_id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
  "answered_count": 12,
  "eligible_player_count": 18
}
```

No option distribution or correctness is revealed during `QUESTION_ACTIVE`.

### `answer.reveal.started`

Receivers: host and all players, with role-specific projections.

Host payload:

```json
{
  "question_id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
  "correct_option_ids": ["a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1"],
  "explanation": "...",
  "statistics": [
    {"option_id": "a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1", "selected_count": 14}
  ],
  "results": [
    {"player_id": "9a5b4bb9-a45a-4f69-855b-6a9a2c1f68bb", "correct": true, "points": 480}
  ],
  "deadline_at": "2026-12-01T12:00:41.350Z"
}
```

Player payload contains only its own result:

```json
{
  "question_id": "75d7bba8-f3f2-4a2b-a581-4f1cf83e0c9f",
  "correct_option_ids": ["a12f4a5b-e7de-4f23-a7d3-5c7f9c8035b1"],
  "explanation": "...",
  "correct": true,
  "points": 480,
  "score": 1680,
  "rank": 4,
  "deadline_at": "2026-12-01T12:00:41.350Z"
}
```

This is the first event in which a player may receive correct answer data.

### `leaderboard.updated`

Receivers: host and all players, with role-specific self data.

```json
{
  "top": [
    {"rank": 1, "player_id": "...", "nickname": "Команда 1", "score": 2400},
    {"rank": 2, "player_id": "...", "nickname": "Команда 2", "score": 2200}
  ],
  "self": {
    "rank": 4,
    "score": 1680
  }
}
```

`self` is omitted from the host projection and contains only the connected player's own data in the player projection. `top` contains no hidden answer data.

### `game.finished`

Receivers: host and all players.

Host payload includes the final podium and an export URL:

```json
{
  "podium": [
    {"rank": 1, "player_id": "...", "nickname": "Команда 1", "score": 4200},
    {"rank": 2, "player_id": "...", "nickname": "Команда 2", "score": 3900},
    {"rank": 3, "player_id": "...", "nickname": "Команда 3", "score": 3700}
  ],
  "export_url": "/api/v1/sessions/8f4f5e34-c5ef-4f93-841c-5f5b4f9bb9a2/results.csv"
}
```

Player payload contains the podium and its own final rank; it does not contain an export URL.

### `connection.heartbeat.ack`

Receivers: sender only.

```json
{
  "server_time": "2026-12-01T12:00:15.000Z"
}
```

### `error`

Receivers: command sender only.

```json
{
  "code": "ALREADY_ANSWERED",
  "message": "Ответ на этот вопрос уже принят.",
  "retryable": false,
  "command_id": "d8d7f6c0-b87c-4b78-8de8-40c6c78d4d89"
}
```

Stable error codes:

`UNAUTHORIZED`, `FORBIDDEN_ROLE`, `SESSION_NOT_FOUND`, `SESSION_FINISHED`, `INVALID_STATE`, `STALE_STATE`, `INVALID_PAYLOAD`, `QUESTION_CLOSED`, `QUESTION_MISMATCH`, `INVALID_OPTION`, `ALREADY_ANSWERED`, `NICKNAME_TAKEN`, `RATE_LIMITED`, `RESYNC_REQUIRED`, `INTERNAL_ERROR`.

## Reconnection protocol

1. The frontend stores the opaque reconnect token and the last received `sequence`.
2. After a socket close, it reconnects to the same session and sends `connection.authenticate` with the token and `last_sequence`.
3. The backend hashes the token, resolves `session_players`, verifies expiry, and loads the current state from Redis or reconstructs it from PostgreSQL.
4. The server emits `connection.accepted`, then a role-filtered `session.snapshot`.
5. A stale player may submit only if the current state is still `QUESTION_ACTIVE` and the question id matches. Scores and previous answers are read from PostgreSQL, so reconnecting cannot reset them.
6. When Redis is unavailable, the game service enters recovery mode, rebuilds the state from PostgreSQL, and rejects new transitions until the state version is consistent.

## Redis keyspace

```text
game:{session_id}:state                         JSON state snapshot, TTL until session purge
game:{session_id}:players                       hash player_id -> presence/connection metadata
game:{session_id}:question:{question_id}:answers hash player_id -> accepted answer metadata
game:{session_id}:connections                   set of connection ids
game:{session_id}:events                        stream for ordered fan-out
game:pin:{pin_code}                             session_id, TTL until session ends + grace period
lock:game:{session_id}                           SET NX PX lock for state transitions
```

Redis is an optimization and coordination layer, not the only durable store. Every accepted answer, state transition and leaderboard snapshot is committed to PostgreSQL before its corresponding broadcast is considered successful.
