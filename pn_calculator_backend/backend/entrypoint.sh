#!/usr/bin/env sh
set -e

# Apply migrations
flask --app wsgi:app db upgrade

# Start server
exec flask --app wsgi:app run --host=0.0.0.0 --port=8000
