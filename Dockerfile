FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev && chmod +x scripts/*.sh

# The service and its managed targets run without root. The application tree
# stays root-owned and read-only to that user; runtime data lives in /tmp.
RUN useradd --system --uid 10001 --no-create-home --home-dir /tmp/duress duress \
    && mkdir -p /tmp/duress \
    && chown duress:duress /tmp/duress

ENV PATH="/app/.venv/bin:$PATH" \
    DURESS_ROOT=/app \
    DURESS_HOME=/tmp/duress \
    HOME=/tmp/duress

USER duress

# The public service is the only thing bound to 0.0.0.0. Managed targets are
# loopback-only and refused otherwise (plan P4f).
CMD ["sh", "-c", "exec duress serve --host 0.0.0.0 --port ${PORT:-8000}"]
