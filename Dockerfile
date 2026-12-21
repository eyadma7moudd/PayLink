FROM python:3.12-slim

WORKDIR /app

# Install Python dependencies
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

# Copy application source, frontend, and development scripts
COPY src ./src
COPY frontend ./frontend
COPY scripts ./scripts

# Copy Alembic configuration and migrations
COPY alembic.ini .
COPY alembic ./alembic

EXPOSE 8000

# Run database migrations before starting FastAPI
CMD ["sh", "-c", "alembic upgrade head && uvicorn src.main:app --host 0.0.0.0 --port 8000"]