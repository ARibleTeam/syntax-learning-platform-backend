# PyMastery Backend

REST API обучающей платформы по Python: теория, задачи с автопроверкой, прогресс, повторения (SM-2), достижения и AI-наставник на GigaChat.

Репозиторий содержит **только бэкенд** (фронтенд вынесен отдельно). Код рассчитан на локальный запуск через Docker.

## Что здесь стоит посмотреть

- **Слоистая архитектура**: `routers` → `services` → `models`, Pydantic-схемы для контрактов API.
- **Асинхронный стек**: FastAPI + SQLAlchemy 2 (async) + PostgreSQL.
- **Безопасность**: JWT (access + refresh), bcrypt, роль админа по whitelist email.
- **Выполнение кода**: изолированная песочница (`sandbox.py`) + вынос тяжёлых операций в **Celery** (run, тесты, AI).
- **Интеграция с LLM**: GigaChat для анализа решений и чата; промпты с защитой от injection (`utils/prompts.py`).
- **Производительность**: Redis-кэш read-эндпоинтов с TTL и инвалидацией, graceful fallback на БД.
- **Предметная логика**: алгоритм **SM-2** для интервальных повторений, генерация задачи дня (Celery Beat + Redis lock).
- **Админка**: REST `/api/admin` — CRUD контента, экспорт/импорт JSON в seed.
- **Тесты**: `backend/tests/` — кэш daily-task, SM-2, выборка reviews.

Полный список эндпоинтов — в Swagger: `http://localhost:8000/docs`

## Стек

| Слой | Технологии |
|------|------------|
| API | FastAPI, Pydantic v2, Uvicorn |
| БД | PostgreSQL, SQLAlchemy 2 (async), asyncpg |
| Кэш / очередь | Redis, Celery (+ Beat) |
| Auth | python-jose (JWT), passlib/bcrypt |
| AI | GigaChat API (опционально, через `GIGACHAT_CREDENTIALS`) |

## Быстрый старт

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

- API: http://localhost:8000  
- Swagger: http://localhost:8000/docs  
- Health: http://localhost:8000/health  

При первом запуске создаётся схема БД, поднимаются seed-данные из `backend/seed_data/` и демо-пользователь.

**Демо-вход:** `demo@example.com` / `password123`  
**Админ** (после логина, тот же email в `ADMIN_EMAILS`): эндпоинты `/api/admin/*`

Интеграция с GigaChat необязательна: без `GIGACHAT_CREDENTIALS` AI-эндпоинты вернут понятную ошибку, остальной API работает.

## Сервисы в Docker Compose

| Сервис | Назначение |
|--------|------------|
| `backend` | FastAPI |
| `db` | PostgreSQL |
| `redis` | Кэш и broker Celery |
| `celery-worker` | Песочница, тесты, AI, достижения |
| `celery-beat` | Задача дня по расписанию |

## Структура

```
backend/
├── app/
│   ├── main.py           # Точка входа
│   ├── routers/          # HTTP-роуты
│   ├── services/         # Бизнес-логика
│   ├── models/           # ORM
│   ├── schemas/          # Request/response
│   ├── utils/            # JWT, sandbox, prompts, SM-2 helpers
│   ├── cache.py          # Redis-кэш
│   ├── celery_tasks.py   # Фоновые задачи
│   └── seed.py           # Первичное наполнение БД
├── seed_data/            # theory.json, tasks.json
├── tests/
├── requirements.txt
└── .env.example
```

## Переменные окружения

Шаблон: `backend/.env.example`. Все значения в примере — **только для локальной разработки**.

## Тесты

```bash
cd backend
pip install -r requirements.txt pytest
pytest tests/
```

## Примечания

- Учётные данные в `docker-compose` и `.env.example` — демо, не для продакшена.
- Схема БД создаётся через `create_all` при старте; Alembic указан в зависимостях и `entrypoint.sh` как опциональный путь для миграций.
