#!/bin/bash
# User Service: migrations -> first admin -> gRPC server + HTTP API.
set -e

echo "Applying database migrations..."
# one-off CLI commands do not need to send telemetry
OTEL_SDK_DISABLED=true flask --app app.wsgi db upgrade

if [ -n "$ADMIN_NAME" ] && [ -n "$ADMIN_PASSWORD" ]; then
    OTEL_SDK_DISABLED=true flask --app app.wsgi create-admin
fi

# Two processes in one container: gRPC AuthService and the REST API.
python -m grpc_server.server &
GRPC_PID=$!
gunicorn --bind 0.0.0.0:8080 --workers 2 app.wsgi:app &
HTTP_PID=$!

# Forward stop signals to both processes
trap 'kill -TERM $GRPC_PID $HTTP_PID 2>/dev/null' TERM INT

# If any of the processes exits, stop the container (Docker restarts it)
wait -n
STATUS=$?
kill -TERM $GRPC_PID $HTTP_PID 2>/dev/null || true
exit $STATUS
