FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    COMMS_ENV=prod

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --upgrade pip && pip install .

EXPOSE 8000

# Render/Railway inject $PORT; default to 8000 locally.
CMD ["sh", "-c", "uvicorn comms_agent.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
