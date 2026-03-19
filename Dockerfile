# Backend Dockerfile
FROM python:3.11-slim

WORKDIR /app

# System dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install psycopg2-binary  # Postgres driver

# Copy code
COPY . .

# Expose port
EXPOSE 8000

# Run server (migrations run automatically in lifespan via _run_db_migrations + init_db)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
