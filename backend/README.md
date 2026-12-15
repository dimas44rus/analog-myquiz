# Backend

Первый вертикальный срез backend реализует доменное ядро игры и development HTTP/WebSocket API. Он покрывает базовый сценарий ведущего и игрока в одном процессе.

SQLite-база `analog_myquiz.db` создаётся автоматически при первом запуске. Seed добавляет три готовых квиза по восемь вопросов; повторный запуск существующие данные не перезаписывает.

## Запуск

Из корня проекта:

```bash
python -m venv .venv
py -3 -m pip install -e ".[dev]"
uvicorn app.main:app --app-dir backend --reload
```

Проверка:

```bash
python -m pytest
python -m ruff check backend
```

## Текущие endpoints

- `GET /api/v1/health`
- `POST /api/v1/sessions` — создать development-сессию из квиза (нужен аккаунт).
- `POST /api/v1/sessions/join` — подключить игрока по PIN-коду.
- `GET /api/quizzes/demo` — публичная библиотека готовых квизов.
- `GET /api/quizzes` — библиотека готовых и личных квизов (нужен аккаунт).
- `POST /api/quizzes` — сохранить многовопросный квиз из конструктора.
- `POST /api/rooms` — создать комнату по `quiz_id`.
- `WS /api/v1/ws/sessions/{session_id}` — host/player WebSocket.

Frontend MVP запускается отдельно на `http://127.0.0.1:5173` и обращается к этому API.

На этом этапе `SessionStore` хранит данные в памяти процесса. Следующая backend-подзадача подключит SQLAlchemy/Alembic и Redis-адаптеры из архитектурного контракта; доменное ядро и WebSocket-события менять не следует.

## WebSocket authentication

После `POST /api/v1/sessions` ведущий подключается с `role: "HOST"` и `access_token` из ответа. После `POST /api/v1/sessions/join` игрок подключается с `role: "PLAYER"` и `reconnect_token`. Первым сообщением должен быть `connection.authenticate`.
