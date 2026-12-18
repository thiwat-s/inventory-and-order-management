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
  USERS ||--o{ ORDERS : creates
  USERS ||--o{ INVENTORY_MOVEMENTS : records
  PRODUCTS ||--|| INVENTORY : has
  PRODUCTS ||--o{ ORDER_ITEMS : purchased_as
  PRODUCTS ||--o{ INVENTORY_MOVEMENTS : changes
  ORDERS ||--|{ ORDER_ITEMS : contains
  ORDERS ||--o{ PAYMENTS : attempts
  ORDERS ||--o{ INVENTORY_MOVEMENTS : explains
  USERS { int id PK; string email UK; string role }
  PRODUCTS { int id PK; string sku UK; numeric price }
  INVENTORY { int id PK; int product_id FK_UK; int quantity }
  ORDERS { int id PK; string status; numeric total }
  ORDER_ITEMS { int id PK; int order_id FK; int product_id FK; numeric unit_price }
  PAYMENTS { int id PK; int order_id FK; string idempotency_key UK }
  INVENTORY_MOVEMENTS { int id PK; int product_id FK; int quantity_delta }
```

Prices, order totals, and payments are denominated in Thai baht (THB). The UI formats them using the `th-TH` locale. Values use `NUMERIC(12,2)` in PostgreSQL and `Decimal` in Python. Order items keep SKU, name, and price snapshots. Database checks prevent negative stock, non-positive item quantities, and negative money values. SKU, account email, and payment keys are unique.

## Run locally

1. Copy `.env.example` to `.env` and set a long random `JWT_SECRET`.
2. Start PostgreSQL with `docker compose up -d db` (or use an existing PostgreSQL instance and set `DATABASE_URL`).
3. In `backend`, create/activate a virtual environment, install `pip install -r requirements.txt`, then run `alembic upgrade head`.
4. Run the API with `uvicorn app.main:app --reload` from `backend`.
5. Register the first account using `POST /api/auth/register`; the first account bootstraps as ADMIN, later public registrations are STAFF. Sign in at the API and use the token in the dashboard.
6. In `frontend`, run `npm install` and `npm run dev`. The dashboard opens at `http://localhost:5173`; the API defaults to `http://localhost:8000/api`.

Alternatively, `docker compose up --build` runs PostgreSQL, API migrations/API, and the frontend. The compose configuration is intended for local development; change default credentials and secrets before using it elsewhere.

## Configuration

| Variable | Purpose | Default |
| --- | --- | --- |
| `DATABASE_URL` | SQLAlchemy PostgreSQL URL | `postgresql+psycopg://stockflow:stockflow@localhost:5432/stockflow` |
| `JWT_SECRET` | JWT signing secret | development-only fallback; replace it |
| `ACCESS_TOKEN_MINUTES` | Access token lifetime | `60` |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Compose database initialization | `stockflow` |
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
| POST/GET | `/payments` | Simulate success/failure and view payment history |
| GET | `/dashboard` | Revenue, counts, low stock, recent orders |

Order creation requires `Idempotency-Key`; payment simulation requires the same header. Product listing supports `q`, `category`, `page`, and `limit`; order listing supports pagination.

## Authentication and roles

Passwords are hashed with Argon2. Login returns a signed JWT with an expiration. Protected routes decode the token and load the active user. The first registered account gets ADMIN so a local installation can be initialized; later signups get STAFF. Product, stock, and user management require ADMIN. For a public deployment, disable public registration or replace bootstrap signup with an explicit operator provisioning workflow.

## Transaction, idempotency, and concurrency

Order creation runs as one SQLAlchemy transaction. It aggregates duplicate product lines, fetches each inventory row in sorted product ID order with `SELECT ... FOR UPDATE`, verifies availability, inserts the order and line snapshots, decrements stock, writes movement history, and stores the idempotency result before commit. An exception rolls back the request transaction. The inventory check constraint is a final integrity guard.

PostgreSQL row locks make buyers of the same last unit wait for each other. Once the first transaction commits its decrement, the next transaction reads the current row quantity and returns `409` if it cannot fulfill the order. Lock ordering reduces deadlock risk. This works at PostgreSQL's default READ COMMITTED isolation: row locking serializes writes to a given inventory record, while unique constraints provide durable duplicate-key protection. The service scopes order idempotency to the authenticated user and takes a transaction-scoped advisory lock per user/key pair so concurrent submissions replay the same committed result safely.

Payment simulation locks the order row, records each attempt under a unique idempotency key, and marks the order PAID only on success. A repeated key with a changed request is rejected. Cancellation locks the order and its inventory rows, only permits PENDING/CONFIRMED states, restores each reserved quantity, and records the reverse movement in the same transaction.

## Tests

From `backend`, install requirements and run `pytest -q`. Unit/API tests default to in-memory SQLite for quick local feedback. The simultaneous-last-unit test is deliberately skipped unless `TEST_DATABASE_URL` points to a dedicated PostgreSQL test database, for example:

```powershell
$env:TEST_DATABASE_URL='postgresql+psycopg://stockflow:stockflow@localhost:5432/stockflow_test'
pytest -q
```

Do not point tests at a database with data you need: the fixture creates and drops the application tables. PostgreSQL is required to exercise real row-level locking and advisory locks.

## Beginner development notes

- Start reading at `backend/app/api/routes.py` for API shape, then follow order creation into `services/orders.py`.
- `models/entities.py` is the source for database relationships; `migrations/versions/0001_initial.py` is the first migration.
- The frontend API client attaches the JWT; pages query through TanStack Query and render reusable headings, stats, status chips, and tables.
- Add a new business rule in a service first, then expose it through a small route and cover it with a test.

## Known limitations

- The frontend is an operations overview; several data-changing workflows are available through documented REST APIs rather than full forms.
- Public account signup is enabled for local setup, and registration has no email verification or rate limiting.
- The simulated payments are not a real gateway, and there is no external customer checkout or shipping workflow.
- The schema starts with a baseline migration and follows with a status constraint migration; future production schema changes should be added as new migrations.
- Automated PostgreSQL concurrency validation requires Docker/PostgreSQL to be running; SQLite cannot prove row-lock behavior.
