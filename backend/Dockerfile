# syntax=docker/dockerfile:1
# =============================================================================
# Imagen multi-stage del backend OCPI (usuario no root + healthcheck).
# Build:  docker build -t ocpi-backend .
# =============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        gcc libpq-dev \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------------------------------------------------------------- runtime ---
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Librerías de WeasyPrint (PDF), PostgreSQL, curl (healthchecks) y libmagic
# (validación de magic bytes de uploads, python-magic — hallazgo P2.3).
RUN apt-get update && apt-get install -y --no-install-recommends \
        libpq5 libpango-1.0-0 libpangoft2-1.0-0 libgdk-pixbuf-2.0-0 \
        shared-mime-info fonts-dejavu-core curl libmagic1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 1000 ocpi

COPY --from=builder /install /usr/local

WORKDIR /app
COPY --chown=ocpi:ocpi . .

RUN mkdir -p /app/media /app/staticfiles && chown -R ocpi:ocpi /app

USER ocpi

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD curl -fsS http://localhost:8000/api/v1/health || exit 1

ENTRYPOINT ["/app/docker/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", \
     "--workers", "3", "--threads", "2", "--timeout", "120"]
