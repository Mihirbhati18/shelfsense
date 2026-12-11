# API image. CPU-only by default; build with --build-arg EXTRAS=api,postgres,vision
# to include PyTorch, CLIP and OWLv2 (large image, GPU recommended).
FROM python:3.10-slim

ARG EXTRAS=api,postgres
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    SHELFSENSE_MEDIA_DIR=/data/media \
    DATABASE_URL=sqlite:////data/shelfsense.db

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir ".[${EXTRAS}]"

COPY alembic.ini ./
COPY migrations ./migrations

RUN useradd --create-home appuser && mkdir -p /data && chown appuser /data
USER appuser
VOLUME ["/data"]
EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn shelfsense.api.main:app --host 0.0.0.0 --port 8000"]
