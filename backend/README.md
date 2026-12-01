# Backend

Первый вертикальный срез backend реализует доменное ядро игры и development HTTP/WebSocket API. Он покрывает базовый сценарий ведущего и игрока в одном процессе.

## Запуск

Из корня проекта:

```bash
python -m venv .venv
python -m pip install -e ".[dev]"
uvicorn app.main:app --app-dir backend --reload
```

Проверка:

```bash
python -m pytest
python -m ruff check backend
```

## Текущие endpoints

- `GET /api/v1/health`
- `POST /api/v1/sessions` — создать development-сессию из квиза.
- `POST /api/v1/sessions/join` — подключить игрока по PIN-коду.
- `WS /api/v1/ws/sessions/{session_id}` — host/player WebSocket.

Frontend MVP запускается отдельно на `http://127.0.0.1:5173` и обращается к этому API.

На этом этапе `SessionStore` хранит данные в памяти процесса. Следующая backend-подзадача подключит SQLAlchemy/Alembic и Redis-адаптеры из архитектурного контракта; доменное ядро и WebSocket-события менять не следует.

## WebSocket authentication

После `POST /api/v1/sessions` ведущий подключается с `role: "HOST"` и `access_token` из ответа. После `POST /api/v1/sessions/join` игрок подключается с `role: "PLAYER"` и `reconnect_token`. Первым сообщением должен быть `connection.authenticate`.
