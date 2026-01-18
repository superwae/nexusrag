#!/bin/bash
# Docker entrypoint script for LynxAI backend

set -e

echo "Starting LynxAI Backend..."

# Wait for PostgreSQL to be ready
echo "Waiting for PostgreSQL to be ready..."
until PGPASSWORD=$POSTGRES_PASSWORD psql -h "postgres" -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c '\q' 2>/dev/null; do
  echo "PostgreSQL is unavailable - sleeping"
  sleep 2
done

echo "PostgreSQL is up - executing migrations"

# Run database migrations
echo "Running Alembic migrations..."
alembic upgrade head

echo "Migrations completed successfully"

# Start the Flask application
echo "Starting Flask application..."
exec python3 scripts/app_modular.py
