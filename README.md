# All Fitness API Gateway

Django REST Framework API for the All Fitness Android app. It owns accounts,
profiles, plans (Routines and Diets), Workout Logs and progress, and asks the
LLM service ([`dadm-llm-service`](../dadm-llm-service)) to generate plans and
alternatives through Generation Tasks on a Redis queue.

The domain vocabulary is defined in [GLOSSARY.md](GLOSSARY.md); architectural
decisions are recorded in [docs/adr](docs/adr).

## Table of contents

- [All Fitness API Gateway](#all-fitness-api-gateway)
  - [Table of contents](#table-of-contents)
  - [Requirements](#requirements)
  - [Setup](#setup)
  - [Environment variables](#environment-variables)
  - [Database](#database)
  - [Run the project](#run-the-project)
  - [Docker Compose](#docker-compose)
  - [API](#api)
  - [Code layout](#code-layout)
  - [Tests and checks](#tests-and-checks)

## Requirements

- Python 3.13 or newer
- [uv](https://docs.astral.sh/uv/)
- Redis and the LLM service for real generation (or Docker Compose, see below)

## Setup

Install the dependencies from the project directory:

```bash
uv sync
```

Copy `.env.example` to `.env` and adjust it. The settings load `.env` with
python-dotenv; variables already set in the process environment win.

```bash
cp .env.example .env
```

## Environment variables

| Variable | Default | Purpose |
| -------- | ------- | ------- |
| `SECRET_KEY` | none (required) | Django secret key. Keep it private. |
| `DEBUG` | `False` | `True` enables Django debug mode. |
| `ALLOWED_HOSTS` | `localhost,127.0.0.1,10.0.2.2` | Comma-separated host names. `10.0.2.2` is the host machine as seen from the Android emulator. |
| `DATABASE_PATH` | `db.sqlite3` in the project | SQLite database file. |
| `REDIS_URL` | `redis://localhost:6379/0` | Redis shared with the LLM service. |
| `LLM_TASK_QUEUE` | `allfitness:tasks:queue` | List the gateway `LPUSH`es Generation Tasks to. |
| `LLM_RESULT_PREFIX` | `allfitness:results:` | Prefix of the result key, followed by the `request_id`. |
| `AI_DEADLINE_SECONDS` | `80` | Time an AI request waits for its results before answering `504 AI_TIMEOUT`. Keep it below the app's 85 s deadline. |
| `AI_POLL_INTERVAL_SECONDS` | `0.5` | How often the result keys are polled. |
| `GENERATION_CLIENT` | `generation.redis_client.RedisGenerationClient` | Dotted path of the Generation client. `generation.fake.FakeGenerationClient` answers with canned plans and needs neither Redis nor the LLM service. |

## Database

The database is SQLite. Apply the migrations with:

```bash
uv run python manage.py migrate
```

Create an admin user when needed (the username is the email):

```bash
uv run python manage.py createsuperuser
```

## Run the project

Start the development server. Bind to `0.0.0.0` so the Android emulator can
reach it at `http://10.0.2.2:8000/api/v1`:

```bash
uv run python manage.py runserver 0.0.0.0:8000
```

To try the app without Redis or the LLM service, use the fake client:

```bash
GENERATION_CLIENT=generation.fake.FakeGenerationClient uv run python manage.py runserver 0.0.0.0:8000
```

The admin site is at <http://127.0.0.1:8000/admin/>.

## Docker Compose

`docker-compose.yml` runs the whole stack: `redis`, `llm-service` (built from
`../dadm-llm-service`, so both repositories must be checked out side by side)
and `gateway` on port 8000.

```bash
docker compose up --build
```

- The LLM service runs with `MOCK_OPENROUTER=true` unless you override it; set
  `MOCK_OPENROUTER=false` and `OPENROUTER_API_KEY` to call the real model.
- The gateway container applies migrations on start and keeps SQLite in the
  `gateway_data` volume.
- It runs gunicorn with threaded workers (`GUNICORN_WORKERS` x
  `GUNICORN_THREADS`, 2 x 32 by default) and a 120 s worker timeout, because
  each AI request holds a thread for up to 80 s (see ADR 0001).
- `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` and `AI_DEADLINE_SECONDS` can be set
  in the shell or in a `.env` file next to `docker-compose.yml`.
- `DEBUG` is off in the container, so the admin is served without its static
  files.

## API

All routes live under `/api/v1` and follow the contracts the Android app
consumes, in `dadm-android-proj/specs/001-allfitness-mvp/contracts/`:
JSON in camelCase, UPPERCASE enums, `Authorization: Bearer <token>` on
everything except register and login, and every error as
`{"code", "message", "fields"}`.

| Contract | Endpoints |
| -------- | --------- |
| [auth.md](../dadm-android-proj/specs/001-allfitness-mvp/contracts/auth.md) | `POST /auth/register`, `POST /auth/login`, `POST /auth/logout`, `GET /me`, `DELETE /me` |
| [profile.md](../dadm-android-proj/specs/001-allfitness-mvp/contracts/profile.md) | `GET /profile`, `PUT /profile` |
| [routine.md](../dadm-android-proj/specs/001-allfitness-mvp/contracts/routine.md) | `GET /routine`, `POST /routine/generate`, `POST /routine/exercises/{exerciseId}/alternative`, `POST /routine/exercises/{exerciseId}/alternative/{proposalId}/accept`, `GET /workout-logs?from&to`, `PUT /workout-logs/{date}/exercises/{exerciseId}`, `POST /workout-logs/{date}/finish` |
| [diet.md](../dadm-android-proj/specs/001-allfitness-mvp/contracts/diet.md) | `GET /diet`, `POST /diet/generate`, `POST /diet/meals/{mealId}/alternative`, `POST /diet/meals/{mealId}/alternative/{proposalId}/accept` |
| [progress.md](../dadm-android-proj/specs/001-allfitness-mvp/contracts/progress.md) | `GET /progress/weights`, `PUT /progress/weights/{date}`, `GET /progress/summary?weekStart` |

Rules the contracts leave to the backend:

- **Today**: any date within one day of the server's UTC date. Exercise marks
  and finishing a Training Session are only accepted for Today
  (`INVALID_DATE`); Weight Entries are rejected after the latest possible
  Today (`FUTURE_DATE`).
- **Regeneration** creates a new Plan and supersedes the Active Plan only after
  the LLM service succeeded. A Diet is generated as seven parallel day tasks;
  if any fails, nothing changes. Exercises keep their id when the new Routine
  has an exercise with the same name (ignoring case and accents) on the same
  day, and Today's marks of exercises that disappeared are dropped.
- **Proposals** expire after 24 hours, once accepted, or when their Plan is no
  longer active or its version changed (accepting one Proposal therefore
  expires the others of that Plan). Accepting edits the Active Plan in place
  and increments its `version`.
- **Nutrition Target** is computed by the gateway from the Profile and the
  latest Weight Entry (Mifflin-St Jeor, an activity factor by days per week and
  a goal factor), and split into meal slots by meals per day. Diet Day totals
  are the sum of the meals' nutrition per serving.
- **Training Summary** counts each day of the week under the Routine that was
  active on that date, so a mid-week Regeneration only changes the remaining
  days.

## Code layout

| Package | Contents |
| ------- | -------- |
| `config` | Settings and root URLs. |
| `api` | Shared HTTP layer: error codes and exception handler, JSON 404/500 views, date rules, strict fields, public ids, test helpers. |
| `accounts` | Custom `User` (email login), hashed Auth Tokens, register/login/logout/me. |
| `profiles` | `Profile` model, validation and views. |
| `plans` | Routine, Diet and Proposal models; services for Regeneration, Alternatives and the Nutrition Target. |
| `progress` | Weight Entries, Workout Logs and the Training Summary. |
| `generation` | `GenerationClient` interface, Redis and fake implementations, task builders and result validation. |

Views stay thin; business rules live in plain service modules
(`*/services/*.py`) so they can be tested directly.

## Tests and checks

Run the test suite (it uses the fake Generation client, so no Redis is needed):

```bash
uv run python manage.py test
```

The Redis client tests run only when a Redis is reachable at `REDIS_URL`; they
simulate the LLM worker by writing the result keys. For example:

```bash
docker run -d --rm --name test-redis -p 6390:6379 redis:7-alpine
REDIS_URL=redis://127.0.0.1:6390/0 uv run python manage.py test generation
docker stop test-redis
```

Run Django's checks and the linters:

```bash
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run ruff check .
uv run ruff format --check .
```
