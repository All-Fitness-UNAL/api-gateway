FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Install dependencies first so they are cached across source changes.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .

RUN useradd --system --create-home appuser \
    && mkdir -p /data \
    && chown -R appuser /app /data
USER appuser

ENV DATABASE_PATH=/data/db.sqlite3 \
    GUNICORN_WORKERS=2 \
    GUNICORN_THREADS=32

EXPOSE 8000

# AI endpoints block a thread for up to AI_DEADLINE_SECONDS (80 s), so gunicorn
# runs threaded workers (gthread) with a timeout above that deadline.
CMD ["sh", "-c", "python manage.py migrate --noinput && exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --worker-class gthread --workers ${GUNICORN_WORKERS} --threads ${GUNICORN_THREADS} --timeout 120 --access-logfile -"]
