# Python-зависимости проекта

## Цель

Добавить понятный способ установить Python-зависимости backend, тестов и проверок качества из одного файла.

## Объём

Перечислить прямые Python runtime- и dev-зависимости из `pyproject.toml`, использовать файл в CI и документации. Зависимости frontend продолжают устанавливаться npm по lock-файлу.

## Ветка

`task/requirements`

## План подзадач

- [x] Добавить `requirements.txt` с прямыми зависимостями backend, тестов и Ruff.
- [x] Обновить CI и команды установки в документации.
- [x] Проверить установку, тесты, сборку и запуск приложения.

## Технические решения

Версионные ограничения повторяют runtime- и dev-зависимости из `pyproject.toml`. Транзитивные зависимости устанавливаются pip автоматически. Frontend использует отдельный npm lock-файл.

## Изменённые файлы

- `requirements.txt` — единый список прямых Python-зависимостей.
- `.github/workflows/backend.yml` — установка Python-зависимостей из нового файла.
- `README.md`, `backend/README.md` — актуальные команды установки и описание разделения Python/npm.
- `CHANGELOG.md` — запись в `Unreleased`.

## Проверка

- `.venv\Scripts\python.exe -m pip install -r requirements.txt` — зависимости установлены.
- `python -m compileall -q backend` — завершилась с кодом 0. Выведено предупреждение о закрытом каталоге `backend/.pytest-tmp`.
- `python -m ruff check backend` — все проверки прошли; Ruff предупредил о недоступном `backend/.pytest-tmp`.
- `python -m pytest -q` — 13 тестов прошли.
- `npm ci` и `npm run build` в `frontend` — успешно, уязвимостей не найдено.
- Backend `/api/v1/health` и frontend `http://127.0.0.1:5173/` вернули HTTP 200.

## Результат

`requirements.txt` подключён в CI и локальные инструкции. Оба сервиса запущены и проверены по HTTP.
