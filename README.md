# Кинотеатр «Восток» — учебный проект

Клиент-серверное веб-приложение: статический фронтенд на HTML/CSS/JavaScript и backend на FastAPI с PostgreSQL. Проект собран по лабораторным работам 1–6.

## Структура

```
backend/
  app/            FastAPI-приложение: маршруты, доступ к данным, безопасность
  testing/        скрипты проверки API, RBAC и целостности транзакций
frontend/
  html/           страницы сайта, панель администратора, страница входа
  css/            стили, токены оформления, тёмная тема
  js/             ES-модули клиентской логики
db/schema.sql     схема и данные cinema_db
deploy/           конфигурация nginx и инструкция по развёртыванию
labs/             отчёты по лабораторным работам и скриншоты
```

## Локальный запуск

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # заполнить DB_PASSWORD и JWT_SECRET_KEY
uvicorn app.main:app --reload --port 8000
```

Секрет для токенов генерируется командой `openssl rand -hex 32`. Схема БД применяется командой `psql -U cinema_app -d cinema_db -f db/schema.sql`.

Начальные пользователи создаются скриптом:

```bash
cd backend
python testing/seed_users.py
```

### Frontend

Каталог `frontend` открывается через Live Server (порт 5500); адрес API задаётся мета-тегом `api-base` в HTML-страницах. Панель администратора — `frontend/html/admin.html`, вход — `frontend/html/login.html`.

## Роли и матрица доступа

| Ресурс | user | manager | admin |
|---|---|---|---|
| `GET /api/v1/products`, `GET /api/v1/products/{id}` | ✓ | ✓ | ✓ |
| `POST /api/v1/products`, `PUT /api/v1/products/{id}` | — | ✓ | ✓ |
| `DELETE /api/v1/products/{id}` | — | — | ✓ |
| `GET /api/v1/users`, `PATCH /api/v1/users/{id}/role` | — | — | ✓ |
| `POST /api/v1/auth/refresh`, `GET /api/v1/auth/me` | ✓ | ✓ | ✓ |

Публичные маршруты: `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/categories`, `POST /api/v1/orders`.

## Проверки

```bash
cd backend
python testing/run_products_crud_checks.py   # CRUD и коды ответов
python testing/test_rbac.py                  # роли, токены, пароли
python testing/run_order_rollback_check.py   # откат транзакции заказа
python testing/run_logging_checks.py         # журналирование
```

## Развёртывание

Мультиконтейнерная сборка (backend, PostgreSQL, nginx) и шаги развёртывания на Alt Linux описаны в `deploy/README.md`.
