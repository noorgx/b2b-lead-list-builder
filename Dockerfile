# syntax=docker/dockerfile:1.7
FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY --from=ghcr.io/astral-sh/uv:0.12 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
# Security patches for the base image, and no pip/setuptools at runtime (uv installs everything; pip vendors
# its own urllib3 and msgpack, which scanners flag).
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends libatomic1 \
 && uv sync --frozen --no-dev \
 && uv run playwright install --with-deps chromium \
 && python -m pip uninstall -y pip setuptools \
 && rm -rf /root/.cache /var/lib/apt/lists/*
RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown app /data
USER app
ENV LEADLIST_DATA_DIR=/data PATH="/app/.venv/bin:$PATH"
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["uvicorn", "leadlist.api:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
