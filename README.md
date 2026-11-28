<div align="center">

# 🏋️ Apex

**Your gym, your numbers. Train, log, and understand your progress.**

![Status](https://img.shields.io/badge/status-in%20development-orange)
![Python](https://img.shields.io/badge/Python-3.15+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)

</div>

---

## ⚡ What is Apex?

Apex is a **gym tracker in development**. It's designed to make training easier by helping you log sets, weights, and RPE, track personal records, and see how your strength and training volume change over time.

It's also the **project that ties together everything I'm learning**: FastAPI backends, databases, real authentication, and a modern frontend.

## 🎯 Planned Features

- 📋 **Exercise catalog** with filters by muscle group and equipment
- 🗂️ **Routines** with planned exercises and sets
- 🔥 **Workout logging** in real time: reps, weight, and RPE per set
- 📈 **History and progress**: max weight and volume per exercise
- 🔐 **Sign-in** with username and password or Google, using `HttpOnly` session cookies
- 📱 **PWA**: install it on your phone and use it at the gym

## 🧱 Stack

| Layer | Current | Planned |
|-------|---------|---------|
| **Backend** | FastAPI · SQLAlchemy · Pydantic · Alembic migrations | API routes for core features |
| **Database** | SQLite configured | PostgreSQL |
| **Frontend** | — | React PWA |
| **Auth** | Username/password · Opaque database-backed sessions | Google OAuth |
| **Tooling** | uv · Ruff · Docker | — |

## 🚀 Getting Started

### Run locally

With Python 3.15+ and [uv](https://docs.astral.sh/uv/), run these commands from the repository root:

```bash
cd backend
uv sync --locked
uv run fastapi dev app/main.py
```

### Run with Docker

With Docker and Docker Compose installed, run this from the repository root:

```bash
docker compose up --build
```

The backend has MVP database models, Alembic migrations, and request and response schemas for exercises, routines, workout sessions, sets, and user profiles. See the [interactive docs](http://localhost:8000/docs) for available routes.

`POST /auth/register` accepts a username, email, and password (15–128 characters). It returns `201 Created` on success, `409 Conflict` if the username or email is already in use, or `422 Unprocessable Content` for invalid input.

`POST /auth/login` accepts `identifier` (a username or email) and `password`. It returns `200 OK` with the user profile and a persistent `__Host-session` cookie for valid credentials, the same `401 Unauthorized` for an unknown account or incorrect password, and `422 Unprocessable Content` for an invalid body. Use HTTPS for requests that send the `Secure` cookie.

`GET /auth/me` returns the signed-in user's profile or `401 Unauthorized` if the session is missing, invalid, or expired. When less than half the idle window remains, a valid session can be extended without changing its token. Configure the idle window and absolute limit with `SESSION_IDLE_DAYS` (default: 30) and `SESSION_ABSOLUTE_DAYS` (default: 90).

`POST /auth/logout` revokes the supplied session and clears its cookie. It returns `204 No Content`, including when already signed out.

### Exercise catalog

`GET /exercises/` requires a valid session and returns a read-only list of catalog exercises. With no filters, it returns the full catalog.

- `muscle_group` matches the primary muscle only.
- `equipment` matches the required equipment. Use `NONE` for exercises that need no equipment.

The filters are optional and combine with AND. For example, `GET /exercises/?muscle_group=CHEST&equipment=DUMBBELL` lists dumbbell exercises whose primary muscle is the chest. Enum values are case-sensitive; invalid values return `422`, and a valid filter with no matches returns `[]`.

### Routines

| Endpoint | Access | Behavior |
|----------|--------|----------|
| `POST /routines/` | Signed in | Creates a routine with its planned exercises and sets (`201`). The session user becomes the owner. Unknown exercise IDs return `422`. |
| `GET /routines/user/{user_id}` | Public | Lists a user's routines, including planned exercises and sets. Returns `[]` if there are no matches. |
| `GET /routines/{routine_id}` | Public | Returns a routine with its planned exercises and sets. |
| `PATCH /routines/{routine_id}` | Owner only | Updates the routine's `name`. |
| `DELETE /routines/{routine_id}` | Owner only | Deletes the routine and its plan (`204`). Existing workouts are preserved. |

Write requests without a valid session return `401`. Updating or deleting another user's routine returns `403`. Requests for a missing routine return `404`.

### Run integration tests

Start the dedicated PostgreSQL test database from the repository root:

```bash
docker compose --profile test up -d --wait db-test
cd backend
uv sync --locked
uv run pytest
uv run pytest --cov=app --cov-report=term-missing
```

The tests use FastAPI's synchronous `TestClient` (backed by HTTPX2 in the pinned version) and override only the database dependency. They exercise sessions, permissions, the exercise catalog, and routines against `app_test` on `127.0.0.1:55432`. To use another PostgreSQL instance, set `TEST_DATABASE_URL` to a `postgresql+psycopg` URL pointing to an `app_test` database. The test user needs permission to create a schema.

The fixtures create the test schema from SQLAlchemy models because the existing Alembic history is SQLite-specific. Each test rolls back its database changes. Stop the test database with `docker compose --profile test stop db-test` from the repository root.

## 🗺️ Roadmap

- [x] SQLite configuration
- [x] Database models (MVP)
- [x] Initial Alembic migration
- [x] Schemas for exercises, routines, workout sessions, sets, and user profiles
- [ ] Username/password and Google OAuth authentication
- [ ] API routes for exercises, routines, workout sessions, and user profiles
- [ ] Frontend bootstrap (PWA)
- [ ] History, PRs, and per-exercise progress
- [ ] Migration to PostgreSQL

**Out of MVP scope (for now):** email/password login, AI-generated plans, social features, and push notifications.

## 🧠 Design Decisions

These design decisions describe planned behavior:

- **RPE** is stored as `Numeric(3, 1)`, with one decimal place (for example, `8.5`).
- **Exercise catalog** is predefined and read-only for users: they cannot create, update, or delete catalog exercises.
- **Routines** are publicly readable; only their owners can modify or delete them.
- **Workout sessions** will be private because they contain personal training data.
- **Workout duration** is `completed_at - started_at`. The server records `completed_at` when the user finishes the workout; individual sets track only whether they are completed.
- **Routine sets** can store planned reps, weight, and RPE. A routine needs at least one exercise, and every exercise needs at least one set, even if its targets are blank. Starting a routine will create separate workout sets so you can log what you actually did without changing the plan.

## 🤝 Contributing

This is a personal project under construction, but if you'd like to suggest improvements, please open an issue before sending a pull request.

---

<div align="center">

*Built in the gym, one set at a time.* 💪

</div>
