# StockFlow

StockFlow is a small but production-minded inventory and order management sample. It demonstrates a FastAPI service, PostgreSQL constraints, atomic stock reservation, idempotent requests, JWT role checks, and a React operations dashboard.

## Architecture

```mermaid
flowchart LR
  Browser[React + TypeScript<br/>TanStack Query] -->|JWT / JSON| API[FastAPI routes]
  API --> Auth[Auth dependencies]
  API --> Services[Order services]
  Services --> ORM[SQLAlchemy 2]
  Auth --> ORM
  ORM --> DB[(PostgreSQL)]
  DB --- Tables[Users · Products · Inventory<br/>Orders · Payments · Movements · Idempotency]
```

Routes handle HTTP validation and authentication; database work uses SQLAlchemy models and the order service. Alembic owns schema changes. Swagger UI is served at `/docs`.

## Technology

- Python 3.12, FastAPI, Pydantic, SQLAlchemy 2, Alembic
- PostgreSQL 16, psycopg 3
- JWT (HS256) and Argon2 password hashes
- React 18, TypeScript, Vite, Tailwind CSS, Axios, React Router, TanStack Query
- Docker Compose and pytest

## Data model

```mermaid
erDiagram
  USERS o|--o{ ORDERS : creates
  USERS o|--o{ INVENTORY_MOVEMENTS : records
  PRODUCTS ||--o| INVENTORY : has
  PRODUCTS ||--o{ ORDER_ITEMS : purchased_as
  PRODUCTS ||--o{ INVENTORY_MOVEMENTS : changes
  ORDERS ||--o{ ORDER_ITEMS : contains
  ORDERS ||--o{ PAYMENTS : attempts
  ORDERS o|--o{ INVENTORY_MOVEMENTS : explains
  USERS {
    int id PK
    string email UK
    string full_name
    string password_hash
    string role
    boolean is_active
    datetime created_at
  }
  PRODUCTS {
    int id PK
    string sku UK
    string name
    string description
    string category
    decimal price
    boolean is_active
    datetime created_at
  }
  INVENTORY {
    int id PK
    int product_id FK "unique: one inventory row per product"
    int quantity
    datetime updated_at
  }
  ORDERS {
    int id PK
    string customer_name
    string status
    decimal total
    int created_by FK
    datetime created_at
  }
  ORDER_ITEMS {
    int id PK
    int order_id FK
    int product_id FK
    string sku_snapshot
    string name_snapshot
    decimal unit_price
    int quantity
  }
  PAYMENTS {
    int id PK
    int order_id FK
    decimal amount
    string status
    string idempotency_key "unique with idempotency_scope"
    string idempotency_scope "unique with idempotency_key"
    string request_hash
    string gateway_result
    datetime reconciled_at
    datetime created_at
  }
  INVENTORY_MOVEMENTS {
    int id PK
    int product_id FK
    int order_id FK
    int actor_id FK
    int quantity_delta
    string reason
    datetime created_at
  }
  IDEMPOTENCY_RECORDS {
    int id PK
    string scope
    string key "unique with scope"
    string request_hash
    string response_json
    datetime created_at
  }
```

Prices, order totals, and payments are denominated in Thai baht (THB). The UI formats them using the `th-TH` locale. Values use `NUMERIC(12,2)` in PostgreSQL and `Decimal` in Python. Order items keep SKU, name, and price snapshots. Database checks prevent negative stock, non-positive item quantities, and negative money values. Payment idempotency keys are unique per caller; the database enforces the `(idempotency_scope, idempotency_key)` pair.

## Run locally

1. For Docker Compose, copy `.env.example` to the repository root as `.env`. For a local backend process, copy it to `backend/.env`. Set a long random `JWT_SECRET` in the file used by your chosen setup.
2. Start PostgreSQL with `docker compose up -d db` (or use an existing PostgreSQL instance and set `DATABASE_URL`).
3. In `backend`, create/activate a virtual environment, install `pip install -r requirements.txt`, then run `alembic upgrade head`.
4. Run the API with `uvicorn app.main:app --reload` from `backend`.
5. From the `backend` folder, run `python -m app.cli admin@example.com --name "Workspace Admin"` and enter a password when prompted. Public signup creates STAFF accounts only.
6. In `frontend`, run `npm install` and `npm run dev`. The dashboard opens at `http://localhost:5173`; the API defaults to `http://localhost:8000/api`.

Alternatively, `docker compose up --build` runs PostgreSQL, API migrations/API, and the frontend. The compose configuration is intended for local development; change default credentials and secrets before using it elsewhere. If changing PostgreSQL credentials, set `COMPOSE_DATABASE_URL` to the matching URL inside the Docker network as well as setting the `POSTGRES_*` values.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL | `postgresql+psycopg://stockflow:stockflow@localhost:5432/stockflow` |
| `JWT_SECRET` | JWT signing secret, at least 32 characters | development-only fallback; replace it |
| `ACCESS_TOKEN_MINUTES` | Access token lifetime | `60` |
| `APP_ENVIRONMENT` | Environment; production rejects the built-in development signing secret | `development` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Compose database initialization | `stockflow` |
| `COMPOSE_DATABASE_URL` | API's in-network database URL; update it to match custom Compose credentials | `...@db:5432/stockflow` |
| `VITE_API_URL` | Frontend API base URL | `http://localhost:8000/api` |

## API outline

All application routes are under `/api`. Use `Authorization: Bearer <token>` after login. FastAPI exposes the full request/response schema at `/docs` and `/openapi.json`.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/auth/register`, `/auth/login` | Create account and obtain access token |
| GET | `/auth/me`, `/users` | Current identity; admin user list |
| GET/POST/PATCH/DELETE | `/products` | Search/list, create, update, deactivate products |
| GET | `/inventory`, `/inventory/movements` | Current stock and stock history |
| POST | `/inventory/receive`, `/inventory/adjust` | Add stock or reduce it safely (admin) |
| POST/GET | `/orders` | Create idempotent order and list orders |
| GET | `/orders/{id}` | Order details |
| POST | `/orders/{id}/confirm`, `/orders/{id}/cancel` | Valid status transitions and stock restoration |
| POST/GET | `/payments` | Simulate success/failure/timeout and view payment history |
| POST | `/payments/{id}/reconcile` | Resolve a timed-out payment from the simulated gateway result |
| GET | `/dashboard` | Revenue, counts, low stock, recent orders |

Order creation requires `Idempotency-Key`; payment simulation requires the same header. Product listing supports `q`, `category`, `page`, `limit`, and admin-only `include_inactive`; order listing supports pagination.

## Authentication and roles

Passwords are hashed with Argon2. Login returns a signed JWT with an expiration. Protected routes decode the token and load the active user. Public registration always creates STAFF. An operator creates the first or additional administrator using the local CLI, so an unauthenticated caller cannot claim ADMIN. Product, stock, and user management require ADMIN. Production configuration rejects the built-in development signing key; set a random `JWT_SECRET` with at least 32 characters. Login rate limiting and email verification remain future work.

## Important technical decisions

- PostgreSQL is used because its row-level locks and transaction-scoped advisory locks support the concurrent order guarantees that SQLite cannot demonstrate.
- `Decimal` in Python and `NUMERIC(12,2)` in PostgreSQL avoid binary floating-point rounding in THB amounts.
- An order, item snapshots, stock decrement, movement record, and idempotency response commit in one transaction, so a failed write rolls them all back.
- Idempotency records use a unique `(scope, key)` database constraint and a request hash. Repeating the same request returns its original result; changing the payload with the same key returns `409`.
- Inventory rows are locked in sorted product-ID order before checking and decrementing stock; the database non-negative check is a second line of defense.
- Payment timeout is kept pending for explicit reconciliation. There is no automatic retry because this sample has no real gateway response to safely reconcile.
- PostgreSQL API integration tests validate rollback, duplicate requests, last-unit concurrency, and payment reconciliation against an isolated `_test` database.

## Transaction, idempotency, and concurrency

Order creation runs as one SQLAlchemy transaction. It aggregates duplicate product lines, fetches each inventory row in sorted product ID order with `SELECT ... FOR UPDATE`, verifies availability, inserts the order and line snapshots, decrements stock, writes movement history, and stores the idempotency result before commit. An exception rolls back the request transaction. The inventory check constraint is a final integrity guard.

PostgreSQL row locks make buyers of the same last unit wait for each other. Once the first transaction commits its decrement, the next transaction reads the current row quantity and returns `409` if it cannot fulfill the order. Lock ordering reduces deadlock risk. This works at PostgreSQL's default READ COMMITTED isolation: row locking serializes writes to a given inventory record, while unique constraints provide durable duplicate-key protection. The service scopes order idempotency to the authenticated user and takes a transaction-scoped advisory lock per user/key pair so concurrent submissions replay the same committed result safely.

Payment simulation locks the order row and records each attempt using an idempotency key scoped to the caller. A timeout remains `PENDING`; it does not mean failure. A pending attempt blocks another payment and cancellation until reconciliation with the simulated gateway result. Reconciliation is idempotent, records the result and timestamp, and marks the order PAID only on success. No automatic payment retry is performed because a real gateway is not integrated; blind retries could charge a customer twice. Cancellation only permits PENDING/CONFIRMED states with no unresolved payment, restores each reserved quantity, and records the reverse movement in one transaction.

## Tests

From `backend`, install requirements and run the suite against a dedicated PostgreSQL test database whose name ends in `_test`. The fixture refuses other database engines/names before dropping application tables. Start the test database and set:

```powershell
$env:TEST_DATABASE_URL='postgresql+psycopg://stockflow:stockflow@localhost:5432/stockflow_test'
pytest -q
```

The fixture creates and drops application tables for test isolation. Never use a production or personal database. PostgreSQL is required to exercise real row-level locking and advisory locks; SQLite cannot prove row-lock behavior.

## Beginner development notes

- Start reading at `backend/app/api/routes.py` for API shape, then follow order creation into `services/orders.py`.
- `models/entities.py` is the source for database relationships; `migrations/versions/0001_initial.py` is the first migration.
- The frontend API client attaches the JWT; pages query through TanStack Query and render reusable headings, stats, status chips, and tables.
- Add a new business rule in a service first, then expose it through a small route and cover it with a test.

## Known limitations

- The frontend covers catalog create/edit/activation/search, stock receipt/adjustment, order creation/detail/transitions, simulated payments/reconciliation, and pagination. User administration forms remain future work.
- Public account signup creates STAFF accounts; an administrator is provisioned locally with `python -m app.cli <email>`. Registration and login do not yet have rate limiting or email verification.
- The simulated payments are not a real gateway, and there is no external customer checkout or shipping workflow.
- The schema starts with a baseline migration and adds status and payment reconciliation changes through later migrations.
- Payments are simulated; reconciliation does not query a real gateway. An operator supplies the simulated gateway result.
- Automated PostgreSQL concurrency validation requires Docker/PostgreSQL to be running; SQLite cannot prove row-lock behavior.
