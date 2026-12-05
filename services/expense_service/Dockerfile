# Build context: repository root (the .proto contract lives in proto/)

# ---------- Stage 1: dependencies + gRPC stubs ----------
FROM python:3.11-slim AS builder

WORKDIR /build
COPY services/expense_service/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# Generate Python stubs from the protobuf contract
COPY proto/ ./proto/
RUN pip install --no-cache-dir grpcio-tools==1.68.1 \
    && mkdir -p /generated \
    && python -m grpc_tools.protoc -I proto \
        --python_out=/generated --grpc_python_out=/generated --pyi_out=/generated \
        proto/auth.proto

# ---------- Stage 2: runtime image ----------
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY --from=builder /install /usr/local
COPY --from=builder /generated ./generated/
COPY services/expense_service/app/ ./app/
COPY services/expense_service/migrations/ ./migrations/
COPY services/expense_service/entrypoint.sh ./entrypoint.sh

RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/healthz/ready')" || exit 1

ENTRYPOINT ["sh", "./entrypoint.sh"]
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "app.wsgi:app"]
