#!/bin/sh
# Expense Service: apply database migrations, then start the application.
set -e

echo "Applying database migrations..."
# one-off CLI commands do not need to send telemetry
OTEL_SDK_DISABLED=true flask --app app.wsgi db upgrade

exec "$@"
