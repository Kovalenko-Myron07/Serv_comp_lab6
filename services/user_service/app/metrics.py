"""Business and technical metrics of the User Service (OpenTelemetry API).

Before init_telemetry() (or with telemetry disabled) the instruments are
no-ops. In Prometheus the counters get the `_total` suffix.
"""

from opentelemetry import metrics

meter = metrics.get_meter("user_service")

registrations = meter.create_counter(
    "user_registrations",
    description="Number of registered users",
)
logins = meter.create_counter(
    "user_logins",
    description="Login attempts by result (success / failure)",
)
token_validations = meter.create_counter(
    "user_grpc_token_validations",
    description="gRPC ValidateToken calls by result (valid / invalid)",
)
interceptor_rejections = meter.create_counter(
    "user_grpc_interceptor_rejections",
    description="gRPC calls rejected by the RBAC interceptor",
)
