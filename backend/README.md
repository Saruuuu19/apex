# Apex Backend

FastAPI backend with SQLAlchemy, Pydantic, Alembic migrations, and SQLite (plus PostgreSQL integration tests).

See the [interactive docs](http://localhost:8000/docs) once the API is running.

## Getting Started

### Run locally

With Python 3.15+ and [uv](https://docs.astral.sh/uv/), run these commands from the repository root:

```bash
cd backend
uv sync --locked
uv run alembic upgrade head
uv run python -m app.seed
uv run fastapi dev app/main.py
```

### Run with Docker

With Docker and Docker Compose installed, run this from the repository root:

```bash
docker compose up --build -d
```

On each container start, the backend applies Alembic migrations and seeds the
exercise catalog in its persistent SQLite volume before starting Uvicorn.
If either step fails, the container exits without starting the API.

## API Overview

The backend has MVP database models, Alembic migrations, and request and response schemas for exercises, routines, workout sessions, sets, and user profiles.

Timestamp fields in API responses use ISO 8601 in UTC (`Z`).

### Auth

- `POST /auth/register` accepts a username, email, and password (15–128 characters). It stores email addresses in lowercase and checks for duplicates without regard to case. It returns `201 Created` on success, `409 Conflict` if the username or email is already in use, or `422 Unprocessable Content` for invalid input.
- `POST /auth/login` accepts `identifier` (a username or email) and `password`. It returns `200 OK` with the user profile and a persistent `__Host-session` cookie for valid credentials, the same `401 Unauthorized` for an unknown account or incorrect password, and `422 Unprocessable Content` for an invalid body. Use HTTPS for requests that send the `Secure` cookie.
- `GET /auth/me` returns the signed-in user's profile or `401 Unauthorized` if the session is missing, invalid, or expired. When less than half the idle window remains, a valid session can be extended without changing its token. Configure the idle window and absolute limit with `SESSION_IDLE_DAYS` (default: 30) and `SESSION_ABSOLUTE_DAYS` (default: 90).
- `POST /auth/logout` revokes the supplied session and clears its cookie. It returns `204 No Content`, including when already signed out.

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

### Workout sessions

All workout endpoints require a valid session. A workout is private to its owner. Requests for a missing workout, a workout owned by another user, or an exercise or set outside the specified parent return `404`.

| Endpoint | Behavior |
|----------|----------|
| `POST /workout-sessions/` | Starts an empty workout (`201`). |
| `POST /workout-sessions/from-routine/{routine_id}` | Starts a workout from a routine the signed-in user owns (`201`). Copies the exercise plan and all sets. |
| `GET /workout-sessions/active` | Returns the workout in progress with its exercises and sets, or `200` with `null`. |
| `GET /workout-sessions/` | Lists the user's workout summaries, newest first, including completed workouts. |
| `GET /workout-sessions/{session_id}` | Returns the full workout. |
| `POST /workout-sessions/{session_id}/complete` | Finishes the workout; repeating the request returns the original completion time. |
| `DELETE /workout-sessions/{session_id}` | Deletes the workout and its exercises and sets (`204`). |
| `POST /workout-sessions/{session_id}/exercises` | Adds a catalog exercise at the specified order, with optional draft sets. |
| `PATCH` or `DELETE /workout-sessions/{session_id}/exercises/{workout_exercise_id}` | Replaces or removes an exercise in an active workout. |
| `POST …/exercises/{workout_exercise_id}/sets` | Adds a draft set to the workout exercise. |
| `PATCH` or `DELETE …/exercises/{workout_exercise_id}/sets/{set_id}` | Updates or removes a set in an active workout. |

Only one workout can be in progress per user. Both start endpoints return `409` if there is already an active workout, with its ID in `detail.session_id` if it is still active. Use `/workout-sessions/active` when opening the app to resume it.

Starting from a routine prefills editable reps, weight, and RPE in separate workout sets, in the template's order. All sets start incomplete. Marking a set complete confirms its current values: reps must be positive, weight cannot be negative, and optional RPE must be between 0 and 10. Replacing an exercise clears its unconfirmed values and is rejected if any of its sets are complete. To finish a workout, it must contain at least one exercise, every exercise must have a set, and all sets must be complete and valid. Exercises and sets can only be edited while the workout is in progress.

## Integration Tests

Start the dedicated PostgreSQL test database from the repository root:

```bash
docker compose --profile test up -d --wait db-test
cd backend
uv sync --locked
uv run pytest
uv run pytest --cov=app --cov-report=term-missing
```

The tests use FastAPI's synchronous `TestClient` (backed by HTTPX2 in the pinned version) and override only the database dependency. They exercise sessions, permissions, the exercise catalog, routines, and workouts against `app_test` on `127.0.0.1:55432`. To use another PostgreSQL instance, set `TEST_DATABASE_URL` to a `postgresql+psycopg` URL pointing to an `app_test` database. The test user needs permission to create a schema.

The fixtures create the test schema from SQLAlchemy models because the existing Alembic history is SQLite-specific. Each test rolls back its database changes. Stop the test database with `docker compose --profile test stop db-test` from the repository root.
