#!/bin/sh
set -e

echo "Waiting for database at ${POSTGRES_HOST:-db}:${POSTGRES_PORT:-5432}..."
until python -c "
import os, psycopg2
psycopg2.connect(
    dbname=os.environ.get('POSTGRES_DB'), user=os.environ.get('POSTGRES_USER'),
    password=os.environ.get('POSTGRES_PASSWORD'), host=os.environ.get('POSTGRES_HOST', 'db'),
    port=os.environ.get('POSTGRES_PORT', '5432'), connect_timeout=3,
).close()
" 2>/dev/null; do
  sleep 1
done
echo "Database is up."

python manage.py migrate --noinput

exec "$@"
