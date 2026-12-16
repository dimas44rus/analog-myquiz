# Backend

Первый вертикальный срез backend реализует доменное ядро игры и development HTTP/WebSocket API. Он покрывает базовый сценарий ведущего и игрока в одном процессе.

SQLite-база `analog_myquiz.db` создаётся автоматически при первом запуске. Seed добавляет три готовых квиза по восемь вопросов; повторный запуск существующие данные не перезаписывает.

## Запуск

Из корня проекта:

```bash
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --reload
```

Файл `requirements.txt` содержит runtime-зависимости backend и инструменты разработки и тестирования. Зависимости frontend устанавливаются отдельно из `frontend/package-lock.json` командой `npm ci`.

Проверка:

```bash
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m ruff check backend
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

## Авторизация и WebSocket

Вход и регистрация возвращают `accessToken` (JWT, HS256, срок 8 часов). Защищённые HTTP-маршруты принимают `Authorization: Bearer <accessToken>`. Выход отзывает токен; таблица отзыва хранит только идентификаторы отозванных токенов до истечения срока. Старые сессионные токены больше не принимаются.

Для локального запуска секрет автоматически создаётся в `backend/.jwt-signing.key` и исключён из Git. В развёртывании задайте `JWT_SECRET` (не менее 32 байт) одинаковым для всех экземпляров; смена ключа завершает все входы. Состояние комнат пока хранится в памяти одного процесса.

Для подключения ведущего первый кадр `connection.authenticate` содержит JWT в `jwt_token` и токен комнаты в `access_token`; оба проверяются, а JWT должен принадлежать создателю комнаты. Игрок подключается по `reconnect_token`, без JWT.
