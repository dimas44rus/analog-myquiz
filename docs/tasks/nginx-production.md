# Nginx для production

## Цель

Подготовить Nginx для раздачи production-сборки React/Vite и проксирования FastAPI API и игровых WebSocket-соединений.

## Объём

Добавить host-based конфигурацию Nginx и направить локальные Vite-запросы `/api/` в FastAPI. Docker-конфигурация не добавляется.

## Ветка

`feature/nginx-production`

## План подзадач

- [x] Добавить Nginx locations для SPA, API и реального WebSocket endpoint.
- [x] Направить frontend API и WebSocket на текущий origin по умолчанию и настроить Vite proxy для разработки.
- [x] Описать production-развёртывание в README и CHANGELOG.

## Технические решения

Production `root` указывает на `/var/www/analog-myquiz/frontend/dist`; API проксируется на FastAPI по `127.0.0.1:8000`. В `server_name` нужно указать production-домен. WebSocket endpoint приложения — `/api/v1/ws/sessions/{session_id}`, с `Upgrade`, `Connection: upgrade` и часовыми таймаутами. Gzip включён для текстовых MIME-типов, а хешированные файлы `/assets/` кэшируются на год. Сайт в production обслуживается с одного origin, поэтому CORS для этого пути не требуется. Конфигурация содержит HTTP listener на порту 80. Для внешнего production нужно добавить HTTPS listener, сертификаты и перенаправление на HTTPS.

## Изменённые файлы

`nginx/default.conf`, `frontend/src/App.jsx`, `frontend/vite.config.js`, `README.md`, `docs/README.md`, `CHANGELOG.md` и этот документ.

## Проверка

`npm run build` завершилась успешно, `ruff check backend/app backend/tests` прошёл, pytest завершился с результатом 12 passed. Через Vite проверены API proxy (`/api/v1/health`, HTTP 200) и WebSocket proxy (`/api/v1/ws/`, handshake успешен). `nginx -t` выполнить нельзя, так как Nginx не установлен в текущем окружении.

## Результат

Добавлена конфигурация Nginx для production и Vite proxy для локальной разработки. Docker-конфигурация не добавлялась.
