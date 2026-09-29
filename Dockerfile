# ---- Base ----
FROM python:3.12.13-slim AS base
WORKDIR /app
ENV PYTHONPATH=/app/src
RUN apt-get update && apt-get install -y --no-install-recommends curl git \
    && rm -rf /var/lib/apt/lists/*

# ---- Dependencies ----
FROM base AS deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && python -m spacy download en_core_web_sm
CMD ["sleep", "infinity"]

# ---- Production image ----
FROM deps AS production
COPY . .
# TODO: no long-running production service exists yet (see Story 4+
# in the roadmap) — src/main.py was a placeholder and has been removed.
# Replace this CMD with a real entrypoint once one exists.
CMD ["python", "-c", "print(\"No production entrypoint yet — see Dockerfile TODO\")"]
