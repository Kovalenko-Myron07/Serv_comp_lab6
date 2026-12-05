# Expense Tracker — Лабораторна робота №6

**Студент:** Коваленко Мирон, номер залікової книжки 4406

Система обліку витрат із двох мікросервісів (User Service і Expense Service,
кожен з власною PostgreSQL; gRPC між ними, REST і JSON-RPC 2.0 для клієнтів)
з єдиним стеком спостережуваності за стандартом **CNCF OpenTelemetry**:

- **наскрізне трасування** — W3C Trace Context передається в HTTP-заголовках
  і в gRPC Metadata, тож запит до Expense Service і його gRPC-виклики до User
  Service видно в **Jaeger UI** як одне дерево spans;
- **метрики** — технічні (HTTP, gRPC, БД) і бізнесові (Counter, Histogram)
  через **OTel Collector** у **Prometheus**;
- **дашборд Grafana** — зберігається в Git як JSON і підтягується
  автоматично через **Grafana Provisioning**;
- **структуровані JSON-логи** з `trace_id` і `span_id` у кожному рядку.

Попередні лабораторні: №2 — REST API, №3 — PostgreSQL / ORM / міграції /
варіант 3, №4 — JWT, Argon2id, RBAC, тести в CI, №5 — мікросервіси, gRPC,
JSON-RPC 2.0.

## Індивідуальне завдання (з ЛР №3)

`V = (N % 3) + 1`, `N = 4406` → `4406 % 3 = 2` → **V = 3 — Рахунки
користувача (Account)**: сутність `Account (id, user_id, balance)`,
поповнення рахунку, автоматичне списання суми витрати з балансу. Логіка
живе в Expense Service.

## Архітектура

```mermaid
flowchart LR
    Client["Клієнт<br/>(Bruno / curl / Frontend)"]

    subgraph US["User Service"]
        UREST["REST :8081<br/>/register /login /users"]
        UGRPC["gRPC :50051<br/>auth.AuthService<br/>+ RBAC Interceptor"]
    end
    UDB[("user-db<br/>PostgreSQL 16")]

    subgraph ES["Expense Service"]
        EREST["REST :8080<br/>/category /account /record"]
        ERPC["JSON-RPC 2.0<br/>POST /rpc"]
        ECLIENT["gRPC client"]
    end
    EDB[("expense-db<br/>PostgreSQL 16")]

    Client -- "REST (login → JWT)" --> UREST
    Client -- "REST + Bearer JWT" --> EREST
    Client -- "JSON-RPC 2.0 + Bearer JWT" --> ERPC
    EREST --> ECLIENT
    ERPC --> ECLIENT
    ECLIENT -- "gRPC / HTTP/2<br/>metadata: authorization" --> UGRPC
    UREST --> UDB
    UGRPC --> UDB
    EREST --> EDB
    ERPC --> EDB
```

### Створення витрати

```mermaid
sequenceDiagram
    actor C as Клієнт
    participant E as Expense Service
    participant I as RBAC Interceptor
    participant U as User Service (AuthService)
    participant EDB as expense-db
    participant UDB as user-db

    C->>E: POST /record або POST /rpc create_record<br/>Authorization: Bearer JWT
    E->>U: gRPC ValidateToken(token)
    U-->>E: is_valid, user_id, roles
    Note over E: auditor → 403, чужий user_id → 403
    E->>I: gRPC GetUser(user_id)<br/>metadata authorization: Bearer JWT
    I->>I: перевірка токена і ролі (user / admin)
    alt токен невалідний / роль не підходить
        I-->>E: UNAUTHENTICATED / PERMISSION_DENIED
        E-->>C: 401 / 403 (або JSON-RPC error)
    else дозволено
        I->>U: виклик передається сервісу
        U->>UDB: SELECT user
        U-->>E: user_id, name, roles (або NOT_FOUND → 404)
        E->>EDB: SELECT account FOR UPDATE, перевірка балансу,<br/>UPDATE balance, INSERT record
        E-->>C: 201 Created / JSON-RPC result
    end
```

## Observability (ЛР №6)

### Архітектура стеку

```mermaid
flowchart LR
    Client["Клієнт"] -- "REST / JSON-RPC<br/>traceparent" --> ES["Expense Service<br/>Flask + SQLAlchemy + gRPC client"]
    ES -- "gRPC + metadata traceparent" --> US["User Service<br/>Flask + gRPC server"]
    ES --> EDB[("expense-db")]
    US --> UDB[("user-db")]

    ES -- "OTLP gRPC :4317<br/>traces + metrics" --> COL["OTel Collector"]
    US -- "OTLP gRPC :4317" --> COL
    COL -- "OTLP" --> J["Jaeger UI :16686"]
    COL -- ":8889 /metrics" --> P["Prometheus :9090"]
    P --> G["Grafana :3000"]
    J --> G
    ES -. "JSON logs + trace_id" .-> STDOUT["docker compose logs"]
    US -. "JSON logs + trace_id" .-> STDOUT
```

| Компонент | Адреса | Що робить |
|-----------|--------|-----------|
| OTel Collector | `4317` (OTLP gRPC), `4318` (OTLP HTTP), `8889` (метрики), `13133` (health) | приймає телеметрію обох сервісів, traces → Jaeger, metrics → Prometheus |
| Jaeger | http://localhost:16686 | дерево spans для кожного запиту |
| Prometheus | http://localhost:9090 | зберігає метрики, scrape `otel-collector:8889` кожні 5 с |
| Grafana | http://localhost:3000 (`admin` / `admin`, перегляд — без логіну) | дашборд «Expense Tracker — мікросервіси» |

Конфігурація — тека `monitoring/`:

```
monitoring/
├── otel-collector-config.yaml              # receivers / processors / exporters / pipelines
├── prometheus/prometheus.yml               # scrape otel-collector:8889
└── grafana/
    ├── provisioning/
    │   ├── datasources/datasources.yaml    # Prometheus (uid prometheus) + Jaeger (uid jaeger)
    │   └── dashboards/dashboards.yaml      # provider: шлях до JSON-дашбордів
    └── dashboards/expense-tracker.json     # експортований дашборд
```

> У методичці Collector експортує traces через exporter `jaeger`. Його
> видалено з OpenTelemetry Collector (з версії 0.85), а Jaeger приймає OTLP
> напряму, тож використано стандартний `otlp/jaeger` → `jaeger:4317`.

### Distributed Tracing

Ініціалізація — `services/*/app/telemetry.py`: `TracerProvider` +
`BatchSpanProcessor` + `OTLPSpanExporter`, `Resource` з `service.name`
(`expense-service` / `user-service`). Пропагатор за замовчуванням —
W3C Trace Context (`traceparent`) + Baggage.

Інструментування:

| Що | Бібліотека | Spans |
|----|-----------|-------|
| Вхідні HTTP-запити | `opentelemetry-instrumentation-flask` | `POST /record`, `POST /rpc`, ... (читає `traceparent` із заголовків) |
| SQL | `opentelemetry-instrumentation-sqlalchemy` | кожен запит до БД з текстом SQL |
| gRPC-клієнт (Expense) | `GrpcInstrumentorClient` | `/auth.AuthService/ValidateToken`, `/GetUser`; додає `traceparent` у **gRPC Metadata** |
| gRPC-сервер (User) | `GrpcInstrumentorServer` | бере батьківський контекст із metadata — server span стає дочірнім до client span |
| Бізнес-логіка | ручний span `charge_account` | атрибути `expense.user_id`, `expense.amount`, `expense.account_id`; подія `insufficient_funds` |

Приклад дерева в Jaeger для `POST /record`:

```
expense-service  POST /record
├── expense-service  /auth.AuthService/ValidateToken      (gRPC client)
│   └── user-service  /auth.AuthService/ValidateToken     (gRPC server)
│       └── user-service  SELECT users                    (SQLAlchemy)
├── expense-service  /auth.AuthService/GetUser            (gRPC client)
│   └── user-service  /auth.AuthService/GetUser           (gRPC server, після RBAC interceptor)
│       └── user-service  SELECT users
├── expense-service  SELECT categories
└── expense-service  charge_account
    ├── expense-service  SELECT accounts ... FOR UPDATE
    ├── expense-service  UPDATE accounts
    └── expense-service  INSERT INTO records
```

Що це одне дерево, перевіряє тест
`services/user_service/tests/test_observability.py`: справжній gRPC-сервер
з інструментуванням, виклик зсередини батьківського span — server span має
той самий `trace_id`, а його parent — client span.

### Метрики

Метрики надсилаються через `PeriodicExportingMetricReader` (кожні 5 с) в
Collector, Collector віддає їх Prometheus з мітками ресурсу
(`service_name="expense-service"`).

| Метрика в Prometheus | Тип | Сервіс | Мітки |
|----------------------|-----|--------|-------|
| `expense_records_created_total` | Counter | expense | `category_scope` (global / personal) |
| `expense_record_amount_bucket/_sum/_count` | Histogram | expense | `category_scope` |
| `expense_insufficient_funds_total` | Counter | expense | — |
| `expense_deposits_total`, `expense_deposit_amount_*` | Counter, Histogram | expense | — |
| `expense_jsonrpc_calls_total` | Counter | expense | `method`, `outcome` (ok / код помилки) |
| `expense_auth_checks_total` | Counter | expense | `result` (valid / invalid / error) |
| `expense_auth_check_duration_seconds_*` | Histogram | expense | `method` (ValidateToken / GetUser) |
| `user_registrations_total` | Counter | user | — |
| `user_logins_total` | Counter | user | `result` (success / failure) |
| `user_grpc_token_validations_total` | Counter | user | `result` |
| `user_grpc_interceptor_rejections_total` | Counter | user | `code` (UNAUTHENTICATED / PERMISSION_DENIED) |
| `http_server_duration_milliseconds_*`, `http_server_active_requests` | Histogram, UpDownCounter | обидва | автоматично з Flask instrumentation |
| `db_client_connections_usage` | UpDownCounter | обидва | автоматично з SQLAlchemy instrumentation |

### Grafana Provisioning

`docker-compose.yaml` монтує:

```yaml
grafana:
  volumes:
    - ./monitoring/grafana/provisioning/datasources:/etc/grafana/provisioning/datasources:ro
    - ./monitoring/grafana/provisioning/dashboards:/etc/grafana/provisioning/dashboards
    - ./monitoring/grafana/dashboards:/etc/grafana/provisioning/dashboards/json_dashboards
```

При старті Grafana створює datasources Prometheus і Jaeger і імпортує
`expense-tracker.json` (він же — домашній дашборд). Панелі: кількість і
сума витрат, поповнення, відмови через нестачу коштів, реєстрації, невдалі
логіни, витрати за хвилину, p50 / p95 суми витрати, JSON-RPC за методами,
HTTP RPS / p95 / 4xx-5xx по сервісах, латентність gRPC-викликів, результати
ValidateToken і відмови interceptor-а. Щоб оновити дашборд: змінити його в
UI → *Share → Export → Save to file* → замінити файл у
`monitoring/grafana/dashboards/`.

### JSON-логи з trace_id

`services/*/app/logging_config.py`: `python-json-logger` +
`OTelTraceContextFilter`, який додає в кожен запис `trace_id` і `span_id`
поточного span (або `"0"`, якщо span немає). Кожен HTTP-запит пише рядок
`request completed`, бізнес-події — окремі рядки (`expense record created`,
`insufficient funds`, `account topped up`, `user logged in`, ...).

```json
{"timestamp": "2026-12-05 10:15:02,431", "level": "INFO", "logger": "app.services", "message": "expense record created", "service": "expense-service", "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736", "span_id": "00f067aa0ba902b7", "record_id": 12, "user_id": 3, "account_id": 5, "amount": 249.99, "remaining_balance": 750.01}
```

За `trace_id` з логу можна відкрити той самий запит у Jaeger
(*Search → Trace ID*).

```bash
docker compose logs -f expense-service user-service
```

### Як перевірити

1. `docker compose up -d --build`.
2. Прогнати колекцію Bruno (або кілька запитів вручну), щоб з'явилися дані.
3. Jaeger — http://localhost:16686 → Service `expense-service` →
   Operation `POST /record` → Find Traces: в одному trace видно spans обох
   сервісів.
4. Prometheus — http://localhost:9090 → запит
   `expense_records_created_total`.
5. Grafana — http://localhost:3000 → дашборд відкривається одразу.
6. Тека **Observability** в Bruno робить ці перевірки через API.

Телеметрію вимкнено в тестах і для одноразових CLI-команд
(`OTEL_SDK_DISABLED=true`).

## Сервіси та порти

| Контейнер | Порт на хості | Призначення |
|-----------|---------------|-------------|
| `user-service` | `8081` | REST: `/register`, `/login`, `/me`, `/users`, `/user/<id>`, `/user/<id>/role`, `/healthz/*` |
| `user-service` | `50051` | gRPC `auth.AuthService` (з server reflection) |
| `user-db` | `5433` | PostgreSQL 16 — таблиця `users` |
| `expense-service` | `8080` | REST: `/category`, `/category/global`, `/account(s)`, `/record`, `/healthz/*` + JSON-RPC `POST /rpc` |
| `expense-db` | `5434` | PostgreSQL 16 — `categories`, `accounts`, `records` |
| `otel-collector` | `4317`, `4318`, `8889`, `13133` | OpenTelemetry Collector |
| `jaeger` | `16686` | Jaeger UI |
| `prometheus` | `9090` | Prometheus |
| `grafana` | `3000` | Grafana |

Бази повністю ізольовані: Expense Service не має доступу до таблиці
`users`, а `user_id` / `owner_id` у його таблицях — звичайні цілі числа.
Існування користувача перевіряється лише через gRPC.

## gRPC: контракт і interceptor

Контракт — `proto/auth.proto`:

```proto
service AuthService {
  rpc ValidateToken (ValidateTokenRequest) returns (ValidateTokenResponse);
  rpc GetUser (GetUserRequest) returns (GetUserResponse);
}
message ValidateTokenResponse { bool is_valid = 1; string user_id = 2; repeated string roles = 3; }
message GetUserResponse { string user_id = 1; string name = 2; repeated string roles = 3; }
```

- **Stubs** генеруються з `.proto` (`grpc_tools.protoc`): у Docker — на
  етапі збірки образу (stage `builder`), локально і в CI —
  `scripts/gen_proto.sh`. Згенеровані файли (`generated/`) не зберігаються в
  Git, імпортуються через `app/proto.py`.
- **ValidateToken** — перевіряє підпис, термін дії і тип JWT, а також що
  користувач досі існує. Expense Service викликає його один раз на HTTP-запит
  (для batch JSON-RPC — один раз на весь batch).
- **GetUser** — викликається при створенні витрати і рахунку. Токен
  користувача передається в **gRPC Metadata** `authorization: Bearer <JWT>`.
- **RBACServerInterceptor** (`services/user_service/grpc_server/interceptors.py`)
  перехоплює виклики до того, як вони потраплять у servicer: дістає токен з
  metadata, перевіряє його і ролі за картою
  `{"/auth.AuthService/GetUser": ("user", "admin")}`. Без токена —
  `UNAUTHENTICATED`, з роллю `auditor` — `PERMISSION_DENIED`
  («Access denied by gRPC RBAC Interceptor»).
- Помилки gRPC перетворюються в HTTP: `NOT_FOUND → 404`,
  `PERMISSION_DENIED → 403`, `UNAUTHENTICATED → 401`, недоступний сервіс →
  `503`.

Перевірка з консолі (якщо встановлений `grpcurl`):

```bash
grpcurl -plaintext localhost:50051 list
grpcurl -plaintext -d '{"token": "<JWT>"}' localhost:50051 auth.AuthService/ValidateToken
grpcurl -plaintext -H "authorization: Bearer <JWT>" -d '{"user_id": "1"}' localhost:50051 auth.AuthService/GetUser
```

## JSON-RPC 2.0 (`POST /rpc` в Expense Service)

Реалізація специфікації — `services/expense_service/app/jsonrpc.py`,
методи — `app/rpc_methods.py` (використовують ті самі схеми валідації і
бізнес-логіку, що й REST). Токен передається один раз у HTTP-заголовку
`Authorization: Bearer <JWT>`.

| Метод | Параметри (named) | Хто може |
|-------|-------------------|----------|
| `create_record` | `category_id`, `amount`, `account_id?`, `user_id?`, `created_at?` | user, admin |
| `get_record` | `record_id` | усі (user — тільки свої) |
| `delete_record` | `record_id` | user (свої), admin |
| `list_records` | `user_id?`, `category_id?` (хоча б один) | усі (user — тільки свої) |
| `list_categories` | — | усі |
| `create_category` | `name` | user, admin |
| `create_global_category` | `name` | admin |
| `delete_category` | `category_id` | user (свої), admin |
| `list_accounts` | `user_id?` | усі (user — тільки свої) |
| `get_account` | `account_id` | усі (user — тільки свої) |
| `create_account` | `user_id?`, `balance?` | user, admin |
| `deposit` | `account_id`, `amount` | user (свої), admin |

Batch-запит:

```json
[
  {"jsonrpc": "2.0", "method": "create_record", "params": {"category_id": 2, "amount": 100.0}, "id": 1},
  {"jsonrpc": "2.0", "method": "create_record", "params": {"category_id": 3, "amount": 45.5}, "id": 2}
]
```

Відповідь:

```json
[
  {"jsonrpc": "2.0", "result": {"record_id": 101, "status": "created", "account_id": 1, "remaining_balance": 900.0}, "id": 1},
  {"jsonrpc": "2.0", "result": {"record_id": 102, "status": "created", "account_id": 1, "remaining_balance": 854.5}, "id": 2}
]
```

За специфікацією:

- кожен елемент batch обробляється незалежно, помилка одного не зупиняє
  інші;
- notification (запит без `id`) виконується, але відповіді не отримує; якщо
  в запиті лише notifications — HTTP `204 No Content`;
- невалідний JSON — `-32700 Parse error`, порожній масив або неправильна
  структура — `-32600 Invalid Request`, невідомий метод — `-32601`,
  невалідні параметри (помилка схеми marshmallow) — `-32602`, непередбачена
  помилка — `-32603`;
- помилки застосунку (діапазон `-32000…-32099`): `-32001` unauthorized,
  `-32003` forbidden, `-32004` not found, `-32009` conflict, `-32010` інші
  помилки запиту (наприклад, `insufficient_funds`), `-32050` User Service
  недоступний. У `error.data` — той самий об'єкт помилки, що повертає REST.

## Ролі та доступи

Ролі й матриця доступів — як у ЛР №4 (`user` — тільки свої дані, чужі →
404; `auditor` — лише читання, запис → 403; `admin` — повний доступ).
Перевірки в Expense Service виконуються на основі ролей, які повертає
`ValidateToken`, і однаково працюють для REST і JSON-RPC.

## Структура репозиторію

```
.
├── proto/auth.proto                 # gRPC-контракт
├── scripts/gen_proto.sh             # генерація stubs
├── services/
│   ├── user_service/
│   │   ├── app/                     # Flask REST: auth, users, health
│   │   ├── grpc_server/             # server.py, servicer.py, interceptors.py
│   │   ├── migrations/              # alembic: users
│   │   ├── tests/                   # REST, JWT, RBAC, gRPC + interceptor
│   │   └── Dockerfile, entrypoint.sh, requirements*.txt
│   └── expense_service/
│       ├── app/
│       │   ├── auth_client.py       # gRPC-клієнт User Service
│       │   ├── security.py          # аутентифікація запитів через gRPC
│       │   ├── jsonrpc.py           # JSON-RPC 2.0 (single, batch, notifications)
│       │   ├── rpc_methods.py       # методи POST /rpc
│       │   ├── services.py          # бізнес-логіка (варіант 3)
│       │   ├── telemetry.py         # OpenTelemetry: traces + metrics (OTLP)
│       │   ├── metrics.py           # бізнес-метрики
│       │   ├── logging_config.py    # JSON-логи з trace_id / span_id
│       │   └── routes/              # REST + /rpc
│       ├── migrations/              # alembic: categories, accounts, records
│       ├── tests/                   # REST, JSON-RPC (протокол + методи)
│       └── Dockerfile, entrypoint.sh, requirements*.txt
├── monitoring/                      # Collector, Prometheus, Grafana provisioning + дашборд
├── bruno_collection/                # REST, JSON-RPC, gRPC і перевірки observability
├── docker-compose.yaml              # 2 сервіси + 2 БД + observability-стек
└── .github/workflows/ci.yml
```

## Запуск

```bash
cp .env.example .env      # необов'язково
docker compose up -d --build
```

Під час старту User Service застосовує свої міграції, створює
адміністратора (`admin` / `admin12345`, змінюється в `.env`) і запускає два
процеси: gRPC-сервер і gunicorn. Expense Service стартує, коли його БД і
User Service здорові.

Перевірка:

```bash
curl http://localhost:8081/healthz/ready
curl http://localhost:8080/healthz/ready     # "user_service": "ok" — gRPC доступний
```

Observability: Jaeger — http://localhost:16686, Prometheus —
http://localhost:9090, Grafana — http://localhost:3000.

Повністю очистити дані: `docker compose down -v`.

## Тести і лінтер

Кожен сервіс тестується окремо:

```bash
pip install -r services/user_service/requirements-dev.txt
./scripts/gen_proto.sh                       # stubs для обох сервісів
cd services/user_service && pytest -v        # REST, JWT, RBAC, gRPC-сервер з interceptor
cd ../expense_service && pip install -r requirements-dev.txt && pytest -v
ruff check .                                 # з кореня репозиторію
```

У тестах User Service піднімається справжній gRPC-сервер на випадковому
порту і викликається через згенеровані stubs (`tests/test_grpc.py`): валідний
/ невалідний токен, токен у metadata, відмова interceptor-а без токена і для
ролі `auditor`, `NOT_FOUND`. У тестах Expense Service gRPC-клієнт підміняється
фейком з тією самою поведінкою (`tests/conftest.py`), перевіряються REST,
JSON-RPC single / batch / notifications / коди помилок.

## Bruno

`bruno_collection/` (OpenCollection YAML). Середовище `local`:
`userServiceUrl = http://localhost:8081`,
`expenseServiceUrl = http://localhost:8080`,
`grpcUrl = grpc://localhost:50051`, `adminName`, `adminPassword`.

Теки (запускати по черзі):

1. **User Service** — реєстрація, логін user / admin / auditor, токени в
   змінні.
2. **gRPC AuthService** — `ValidateToken`, `GetUser` з токеном у metadata,
   без metadata (UNAUTHENTICATED), з токеном аудитора (PERMISSION_DENIED),
   неіснуючий користувач (NOT_FOUND). Для gRPC у Bruno потрібно увімкнути
   gRPC у Preferences → Beta (у старіших версіях); сервер підтримує
   reflection, тож методи підтягуються автоматично.
3. **Expense Service REST** — категорії, рахунок, поповнення, витрата.
4. **JSON-RPC 2.0** — single, batch з двох `create_record` (як у
   методичці), змішаний batch, batch з помилками, notification, запит без
   токена, порожній batch.
5. **Observability** — health Collector-а, сервіси й traces у Jaeger API,
   запити до Prometheus API, дашборд у Grafana API (змінні `jaegerUrl`,
   `prometheusUrl`, `grafanaUrl`, `collectorHealthUrl`).
6. **Cleanup**.

## CI

`.github/workflows/ci.yml`:

- job **test** (matrix: `user_service`, `expense_service`) — PostgreSQL 16
  як service container, генерація stubs, `ruff`, `pytest`, перевірка
  міграцій кожного сервісу;
- job **integration** — `docker compose up --build` усієї системи і
  smoke-тест: реєстрація й логін у User Service, запити до Expense Service
  (ValidateToken і GetUser через gRPC), JSON-RPC batch з перевіркою балансу,
  `401` без токена; далі перевіряє стек спостережуваності: health
  Collector-а, обидва сервіси в Jaeger, метрику
  `expense_records_created_total` у Prometheus з міткою `service_name`,
  автоімпортований дашборд у Grafana і JSON-логи з ненульовим `trace_id`.
