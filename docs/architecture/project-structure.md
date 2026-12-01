# Структура проекта

Ниже зафиксирована целевая структура MVP. Каталоги создаются вместе с первой реализацией соответствующей подсистемы; пустые каталоги не добавляются только ради структуры.

```text
analog-myquiz/
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   └── v1/
│   │   │       ├── auth.py
│   │   │       ├── quizzes.py
│   │   │       ├── sessions.py
│   │   │       └── websocket.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── security.py
│   │   │   └── logging.py
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   └── redis.py
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   │   ├── quiz_service.py
│   │   │   ├── session_service.py
│   │   │   ├── scoring_service.py
│   │   │   └── game/
│   │   │       ├── state_machine.py
│   │   │       ├── state_store.py
│   │   │       ├── event_bus.py
│   │   │       └── websocket_manager.py
│   │   └── workers/
│   │       └── game_clock.py
│   ├── migrations/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── fixtures/
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── components/
│   │   ├── features/
│   │   │   ├── organizer/
│   │   │   ├── host/
│   │   │   └── player/
│   │   ├── lib/
│   │   ├── pages/
│   │   ├── realtime/
│   │   └── types/
│   └── tests/
│       └── e2e/
├── docs/
├── infra/
│   ├── docker-compose.yml
│   └── nginx/
├── .env.example
├── AGENTS.md
├── CHANGELOG.md
└── README.md
```

## Границы модулей

- `api` принимает HTTP/WebSocket-команды и преобразует их в application-сервисы. Доменная логика не размещается в обработчиках.
- `models` содержит SQLAlchemy-модели постоянных данных. `schemas` содержит Pydantic-контракты внешнего API.
- `repositories` отвечает только за чтение и запись PostgreSQL.
- `services/game` является единственным владельцем переходов конечного автомата и расчёта игровых событий.
- `db/redis.py` предоставляет подключение и примитивы Redis, но не содержит правил игры.
- `workers/game_clock.py` проверяет дедлайны серверных состояний. Источник времени и дедлайна — сервер, а не браузер.
- `features/player` не получает модели с полем `is_correct` до события `answer.reveal.started`.
