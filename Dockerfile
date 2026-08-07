# ---- Base ----
FROM python:3.12.13-slim AS base
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends curl git \
    && rm -rf /var/lib/apt/lists/*

# ---- Dependencies ----
FROM base AS deps
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
CMD ["sleep", "infinity"]

# ---- Production image ----
FROM deps AS production
COPY . .
CMD ["python", "src/main.py"]
