# The recipe for the Python image. The API, the worker and the table updates all use this one image.

# Part 1: the workshop. It installs the packages, and is thrown away afterwards.
FROM python:3.13-slim-trixie AS workshop
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
# Only the packages, not our code. So this slow step runs again only when the package list changes.
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project

# Part 2: the image that really runs. Python, the packages and our code, and nothing else.
FROM python:3.13-slim-trixie
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# A user without special rights. If somebody breaks into the app, they are not the boss of the container.
RUN useradd --uid 1000 pwork
COPY --from=workshop /srv/.venv .venv
COPY alembic.ini ./
COPY migrations migrations
COPY app app
USER pwork
# 0.0.0.0: listen to the other containers too. 127.0.0.1 would mean "only this container".
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
