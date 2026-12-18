FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --extra drivers --no-install-project
COPY README.md LICENSE ./
COPY nonebot/ nonebot/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --extra drivers --no-editable

FROM python:3.12-slim-bookworm
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --uid 10001 --create-home bot
COPY --from=build /app/.venv /app/.venv
COPY examples/bot.py examples/bot.py
USER bot
CMD ["python", "examples/bot.py"]
