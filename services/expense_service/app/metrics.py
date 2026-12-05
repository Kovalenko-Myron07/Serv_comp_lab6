"""Business and technical metrics of the Expense Service (OpenTelemetry API).

Instruments are created through the global meter: before init_telemetry()
(or with telemetry disabled) they are no-ops. In Prometheus the counters
get the `_total` suffix, histograms `_bucket` / `_sum` / `_count`.
"""

from opentelemetry import metrics

meter = metrics.get_meter("expense_service")

records_created = meter.create_counter(
    "expense_records_created",
    description="Number of created expense records",
)
record_amount = meter.create_histogram(
    "expense_record_amount",
    description="Amount of created expense records (UAH)",
)
insufficient_funds = meter.create_counter(
    "expense_insufficient_funds",
    description="Expenses rejected because the account balance was too low",
)
deposits = meter.create_counter(
    "expense_deposits",
    description="Number of account top-ups",
)
deposit_amount = meter.create_histogram(
    "expense_deposit_amount",
    description="Amount of account top-ups (UAH)",
)
jsonrpc_calls = meter.create_counter(
    "expense_jsonrpc_calls",
    description="JSON-RPC calls by method and outcome",
)
auth_checks = meter.create_counter(
    "expense_auth_checks",
    description="Token checks through the User Service (gRPC ValidateToken)",
)
auth_check_duration = meter.create_histogram(
    "expense_auth_check_duration",
    unit="s",
    description="Duration of gRPC calls to the User Service",
)
