FROM python:3.12-slim-trixie AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.16 /uv /bin/uv
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --no-install-project
COPY backend/src backend/src
RUN uv sync --locked --no-dev --no-editable

FROM python:3.12-slim-trixie
RUN useradd --system --uid 10001 app
COPY --from=build /srv/.venv /srv/.venv
ENV PATH="/srv/.venv/bin:$PATH"
USER app
EXPOSE 8000
CMD ["uvicorn", "app.api.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
