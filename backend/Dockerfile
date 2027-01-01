FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so Docker can cache this layer
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

# Run as a normal user. No secrets are copied into the image:
# OPENAI_API_KEY and DATABASE_URL arrive as environment variables at runtime.
RUN useradd --create-home appuser && mkdir -p uploads && chown appuser uploads
USER appuser

EXPOSE 8000

# Bring the database schema up to date, then start the API
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
