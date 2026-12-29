FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /bin/uv
WORKDIR /app

# Dependencies first: this layer is reused until the lock file changes.
COPY pyproject.toml uv.lock ./
RUN UV_COMPILE_BYTECODE=1 uv sync --frozen --no-dev

COPY app app
COPY migrations migrations

RUN useradd --system --uid 10001 invoiceiq
USER invoiceiq

ENV PATH="/app/.venv/bin:$PATH" PORT=8000
# The host has no separate release step, so migrations run at start. Applied ones are skipped.
CMD ["sh", "-c", "python -m app.migrate && exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
