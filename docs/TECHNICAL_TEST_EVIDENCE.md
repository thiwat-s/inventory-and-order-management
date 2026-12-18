# StockFlow — Technical Test Evidence

**Run date:** 2026-12-18  
**Database:** Dedicated PostgreSQL `stockflow_test` (PostgreSQL 16)  
**Scope:** Business-critical API behavior, persistence, transaction boundaries, concurrency, and role/configuration checks.

## Safety and method

The evidence tests ran only with `TEST_DATABASE_URL` set to `stockflow_test`. The test fixture refuses a non-PostgreSQL URL or a database name that does not end in `_test`; it drops and recreates the application tables before each test. The separate `stockflow` development database was not used by these tests.

Requests go through FastAPI's `TestClient`. Concurrency cases use two worker threads synchronized with a barrier and connect to PostgreSQL, so the checks exercise PostgreSQL row locks and advisory locks. A second SQLAlchemy connection reads persisted row counts, statuses, stock, and movement totals after each action. Test accounts, names, SKUs, keys, and order contents are synthetic. No tokens, passwords, or signing secrets are included here.

## Results

| Test | Initial database state | Action and expected result | Actual response | Persisted database state | Result |
| --- | --- | --- | --- | --- | --- |
| `test_evidence_order_idempotency_and_persisted_rows` | Clean test tables; one product with stock **4** | Submit one order twice with the same key, then reuse the key with a changed payload. Expect one order, replay on repeat, and `409` for changed payload. | `201`, `201` (`replayed=true`), `409` | 1 product, 1 inventory row, 1 order (`PENDING`), 1 order item, 1 idempotency record, 2 movements (initial stock and reservation), stock **3**, zero negative-stock rows. | **PASS** |
| `test_evidence_concurrent_order_same_key` | Clean test tables; one product with stock **3** | Two barrier-synchronized requests submit the same payload/key concurrently. Expect both responses to refer to the same order and one request to replay. | `201`, `201`; same order ID; replay flags `false` and `true` | 1 order, 1 item, 1 idempotency record, stock **2**, order movement total **−1**, zero negative-stock rows. | **PASS** |
| `test_evidence_payment_timeout_replay_concurrency_and_reconciliation` | Clean test tables; one product with stock **5** | Create an order; simulate a timeout; retry the same key; try a different payment key while pending; reconcile as success; replay reconciliation; then send two synchronized success payments with the same key for a second order. | Timeout `201` / `PENDING`; same-key retry `201` / replay; new attempt while pending `409`; reconciliation `200` / `SUCCEEDED`; reconciliation replay `200`; concurrent payment requests `201`, `201` with one replay. | Before reconciliation, the payment row was `PENDING`; the extra attempt created no payment row. At completion: 2 orders (`PAID`, `PAID`), 2 items, 2 payments (both `SUCCEEDED`), 2 idempotency records, stock **3**, zero negative-stock rows. | **PASS** |
| `test_evidence_two_users_race_for_last_unit` | Clean test tables; one product with stock **1**; two separately registered STAFF users | Two different users submit purchases simultaneously using distinct idempotency keys. Expect exactly one order to succeed. | `201`, `409` | 1 order (`PENDING`), 1 item, 1 idempotency record, 2 movements (initial stock and one reservation), stock **0**, order movement total **−1**, zero negative-stock rows. | **PASS** |
| `test_evidence_rollback_and_cancellation_are_atomic` — rollback | Clean test tables; one product with stock **3** and one initial-stock movement | Inject a failure while adding the order inventory movement. Expect the whole order transaction to roll back. | `500` from the injected failure | 0 orders, 0 items, 0 payments, 0 idempotency records; only the original initial-stock movement remains; stock **3**. | **PASS** |
| `test_evidence_rollback_and_cancellation_are_atomic` — cancellation | Same test, after rollback; stock remains **3** | Cancel a newly created order twice. Expect the first cancellation to restore stock once and the second transition to be rejected. | `200`, then `409` | 1 order (`CANCELLED`), 1 item, 3 movements total (initial, order reservation, one cancellation reversal), stock **3**. | **PASS** |
| `test_evidence_rollback_and_cancellation_are_atomic` — pending-payment cancellation | Same test after the cancellation check; a second order reserves one unit | Create a timed-out payment, then try to cancel its order. Expect cancellation to be blocked until reconciliation. | Payment `201` / `PENDING`; cancellation `409` | 2 orders (`CANCELLED`, `PENDING`), 2 items, 1 payment (`PENDING`), 4 movements, stock **2**, zero negative-stock rows. | **PASS** |
| `test_evidence_authorization_and_production_secret_validation` | Clean test tables plus the fixture's ADMIN account | Register publicly; try ADMIN-only routes as STAFF; access the user list as ADMIN; check missing/invalid JWT and construct production settings without a secret and with a short secret. | Registration role `STAFF`; missing/invalid JWT `401`; STAFF user-list/product-write `403`; ADMIN user-list `200`. Both invalid production settings raise validation errors. | The public registration row has role `STAFF`; denied product write creates no product. ADMIN access succeeds. | **PASS** |

## Sanitized run output

Command executed from `backend`:

```powershell
$env:TEST_DATABASE_URL='postgresql+psycopg://<test-user>:<test-password>@localhost:5432/stockflow_test'
python -m pytest -q -s tests/test_technical_evidence.py
```

Focused evidence file: **6 passed, 0 failed, 0 skipped**. Full backend suite: **18 passed, 0 failed, 0 skipped**. The test output reported the response codes and database snapshots summarized above. It contained dependency deprecation warnings from Starlette/AnyIO and `python-jose`; these did not fail the run.

## Findings and limitations

- No confirmed application-code bug was found in the scenarios exercised. Only the evidence test harness needed corrections during setup; the final evidence run passed.
- The timeout and reconciliation are simulations. An operator supplies the simulated gateway outcome; this does not verify integration with a real payment provider or an external source of truth.
- Concurrent requests were synchronized in separate worker threads through `TestClient` against PostgreSQL. This validates database concurrency behavior, not a production network path, load behavior, or a multi-instance deployment.
- Production secret validation was exercised directly through the settings model. The application was not launched in production mode and no deployment configuration was changed.
- No screenshots were captured. Sanitized test logs and direct database assertions are the available evidence.
- The run emitted only dependency deprecation warnings; upgrading dependencies and assessing authentication rate limiting remain outside this focused verification.
