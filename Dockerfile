# syntax=docker/dockerfile:1

# ---- Base ----
FROM python:3.12.13-slim AS base
WORKDIR /app
ENV PYTHONPATH=/app/src \
    PIP_RETRIES=10 \
    PIP_TIMEOUT=60 \
    PIP_RESUME_RETRIES=10 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# ---- Runtime dependencies ----
# CPU-only torch first (the CUDA wheels add several GB and no GPU is used), then the
# pinned runtime requirements, then the spaCy model that unstructured's Markdown
# partitioning needs (a non-root user could not install it at runtime).
FROM base AS runtime-deps
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install torch==2.13.0 --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements.txt
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m spacy download en_core_web_sm

# ---- Dev (the docker compose target): runtime + test/lint tooling ----
FROM runtime-deps AS dev
COPY requirements-dev.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install -r requirements-dev.txt
CMD ["sleep", "infinity"]

# ---- Production image: runtime dependencies only, no dev tools ----
FROM runtime-deps AS production
COPY . .
# TODO: no long-running production service exists yet (see Story 4+
# in the roadmap) — src/main.py was a placeholder and has been removed.
# Replace this CMD with a real entrypoint once one exists.
CMD ["python", "-c", "print(\"No production entrypoint yet — see Dockerfile TODO\")"]
