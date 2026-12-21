# 📡 Signals → https://194-242-56-10.sslip.io/m/gh
# ==========================================
# Etapa 1: Builder de dependencias y paquete
# ==========================================
FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src/ ./src/

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

RUN pip install --upgrade pip setuptools wheel && \
    pip install . && \
    pip install "fastapi>=0.115.0" "uvicorn[standard]>=0.32.0" "redis>=5.2.0" "psycopg[binary]>=3.2.0" "pytest>=8.3.0"

# ==========================================
# Etapa 2: Runtime ligero y seguro
# ==========================================
FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/src" \
    CATALOG_CACHE_DIR="/app/.cache"

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/* && \
    groupadd -r tcg && useradd -r -g tcg -d /app -s /sbin/nologin appuser

COPY --from=builder /opt/venv /opt/venv
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY tests/ ./tests/

RUN mkdir -p /app/.cache/magic /app/.cache/duel_monsters /app/.cache/ygo /app/.cache/pokemon && \
    chown -R appuser:tcg /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uvicorn", "card_tcg_ia.api.app:app", "--host", "0.0.0.0", "--port", "8000"]