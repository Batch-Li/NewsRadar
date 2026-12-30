FROM ghcr.io/astral-sh/uv:0.13.10 AS tools
FROM python:3.11-slim AS python-base
WORKDIR /app
COPY --from=tools /uv /usr/local/bin/uv
ENV UV_PYTHON_DOWNLOADS=never

FROM python-base AS build
COPY pyproject.toml uv.lock README.md COPYRIGHT.md ./
COPY third_party/licenses/ third_party/licenses/
COPY profiles/ profiles/
COPY src/ src/

# EXTRAS accepts either spaces or commas between optional dependency names.
ARG EXTRAS=""
RUN set -ef; \
    set --; \
    for name in $(printf '%s' "$EXTRAS" | tr ',' ' '); do \
        set -- "$@" --extra "$name"; \
    done; \
    uv sync --frozen --no-dev "$@"

FROM python-base AS runtime
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_NO_SYNC=1
COPY --from=build /app/ /app/
RUN useradd --uid 10001 --create-home --user-group newsradar \
    && install -d -o newsradar -g newsradar /app/data
COPY --chown=newsradar:newsradar data/ /app/data/
VOLUME ["/app/data"]
USER newsradar
ENTRYPOINT ["uv", "run", "newsradar"]
CMD []
