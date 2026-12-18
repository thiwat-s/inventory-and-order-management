"""Focused, PostgreSQL-only evidence for critical StockFlow business guarantees."""
import concurrent.futures
import json
import os
import threading

import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session as OrmSession

from app.core.config import Settings
from app.models import Inventory, InventoryMovement, IdempotencyRecord, Order, OrderItem, Payment, Product


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def make_product(client, token, stock=3):
    response = client.post("/api/products", headers=auth(token), json={
        "sku": "QA-SKU", "name": "QA Widget", "category": "QA", "price": "20.00", "initial_stock": stock
    })
    assert response.status_code == 201
    return response.json()["id"]


def make_order(client, headers, product_id, key, quantity=1):
    return client.post("/api/orders", headers={**headers, "Idempotency-Key": key}, json={
        "customer_name": "Sanitized QA Buyer",
        "items": [{"product_id": product_id, "quantity": quantity}],
    })


def db_snapshot():
    # This URL is guarded in conftest.py and must point to a dedicated *_test database.
    engine = create_engine(os.environ["TEST_DATABASE_URL"], pool_pre_ping=True)
    with OrmSession(engine) as db:
        result = {
            "products": db.scalar(select(func.count(Product.id))),
            "inventory_records": db.scalar(select(func.count(Inventory.id))),
            "orders": db.scalar(select(func.count(Order.id))),
            "items": db.scalar(select(func.count(OrderItem.id))),
            "payments": db.scalar(select(func.count(Payment.id))),
            "movements": db.scalar(select(func.count(InventoryMovement.id))),
            "idempotency_records": db.scalar(select(func.count(IdempotencyRecord.id))),
            "stock": db.scalar(select(Inventory.quantity).order_by(Inventory.id).limit(1)),
            "negative_stock_rows": db.scalar(select(func.count(Inventory.id)).where(Inventory.quantity < 0)),
            "order_movement_delta": db.scalar(select(func.coalesce(func.sum(InventoryMovement.quantity_delta), 0)).where(InventoryMovement.reason == "ORDER")),
            "net_movement_delta": db.scalar(select(func.coalesce(func.sum(InventoryMovement.quantity_delta), 0))),
            "order_statuses": list(db.scalars(select(Order.status).order_by(Order.id))),
            "payment_statuses": list(db.scalars(select(Payment.status).order_by(Payment.id))),
        }
    engine.dispose()
    return result


def test_evidence_order_idempotency_and_persisted_rows(client, token):
    headers = auth(token)
    product_id = make_product(client, token, stock=4)
    first = make_order(client, headers, product_id, "qa-order-idem")
    replay = make_order(client, headers, product_id, "qa-order-idem")
    changed = client.post("/api/orders", headers={**headers, "Idempotency-Key": "qa-order-idem"}, json={
        "customer_name": "Different Buyer", "items": [{"product_id": product_id, "quantity": 2}],
    })
    snapshot = db_snapshot()
    assert (first.status_code, replay.status_code, replay.json()["replayed"], changed.status_code) == (201, 201, True, 409)
    assert snapshot["orders"] == snapshot["items"] == snapshot["idempotency_records"] == 1
    assert snapshot["stock"] == 3 and snapshot["order_statuses"] == ["PENDING"]
    assert snapshot["negative_stock_rows"] == 0 and snapshot["order_movement_delta"] == -1
    print("EVIDENCE order_idempotency", json.dumps({"initial_stock": 4, "responses": [first.status_code, replay.status_code, changed.status_code], "replayed": replay.json()["replayed"], "db": snapshot}))


def test_evidence_concurrent_order_same_key(client, token):
    product_id = make_product(client, token, stock=3)
    headers = {**auth(token), "Idempotency-Key": "qa-order-race"}
    barrier = threading.Barrier(2)
    def submit(_):
        barrier.wait(timeout=10)
        return client.post("/api/orders", headers=headers, json={
            "customer_name": "Concurrent QA Buyer", "items": [{"product_id": product_id, "quantity": 1}]
        })
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(submit, [0, 1]))
    snapshot = db_snapshot()
    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert sorted(response.json()["replayed"] for response in responses) == [False, True]
    assert snapshot["orders"] == snapshot["items"] == snapshot["idempotency_records"] == 1
    assert snapshot["stock"] == 2
    assert snapshot["negative_stock_rows"] == 0 and snapshot["order_movement_delta"] == -1
    print("EVIDENCE concurrent_order_same_key", json.dumps({"responses": [response.status_code for response in responses], "order_ids_equal": True, "db": snapshot}))


def test_evidence_payment_timeout_replay_concurrency_and_reconciliation(client, token):
    headers = auth(token)
    product_id = make_product(client, token, stock=5)
    timed_out_order = make_order(client, headers, product_id, "qa-timeout-order").json()
    timeout_headers = {**headers, "Idempotency-Key": "qa-timeout-payment"}
    timeout = client.post("/api/payments", headers=timeout_headers, json={"order_id": timed_out_order["id"], "timeout": True})
    replay = client.post("/api/payments", headers=timeout_headers, json={"order_id": timed_out_order["id"], "timeout": True})
    blocked = client.post("/api/payments", headers={**headers, "Idempotency-Key": "qa-new-while-pending"}, json={"order_id": timed_out_order["id"], "success": True})
    before_reconcile = db_snapshot()
    assert before_reconcile["payment_statuses"] == ["PENDING"]
    reconciled = client.post(f"/api/payments/{timeout.json()['id']}/reconcile", headers=headers, json={"success": True})
    reconcile_replay = client.post(f"/api/payments/{timeout.json()['id']}/reconcile", headers=headers, json={"success": True})

    concurrent_order = make_order(client, headers, product_id, "qa-concurrent-pay-order").json()
    payment_headers = {**headers, "Idempotency-Key": "qa-concurrent-payment"}
    barrier = threading.Barrier(2)
    def pay(_):
        barrier.wait(timeout=10)
        return client.post("/api/payments", headers=payment_headers, json={"order_id": concurrent_order["id"], "success": True})
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        concurrent_responses = list(pool.map(pay, [0, 1]))
    snapshot = db_snapshot()
    assert timeout.status_code == 201 and timeout.json()["status"] == "PENDING"
    assert replay.status_code == 201 and replay.json()["replayed"] is True
    assert blocked.status_code == 409 and before_reconcile["payments"] == 1
    assert reconciled.status_code == 200 and reconciled.json()["status"] == "SUCCEEDED"
    assert reconcile_replay.status_code == 200 and reconcile_replay.json()["replayed"] is True
    assert [response.status_code for response in concurrent_responses] == [201, 201]
    assert concurrent_responses[0].json()["id"] == concurrent_responses[1].json()["id"]
    assert sorted(response.json()["replayed"] for response in concurrent_responses) == [False, True]
    assert snapshot["payments"] == 2
    print("EVIDENCE payment_reliability", json.dumps({"timeout": timeout.status_code, "pending_status": "PENDING", "same_key_replay": replay.json()["replayed"], "new_attempt_while_pending": blocked.status_code, "reconcile": reconciled.json()["status"], "reconcile_replay": reconcile_replay.json()["replayed"], "concurrent_statuses": [r.status_code for r in concurrent_responses], "db": snapshot}))


def test_evidence_two_users_race_for_last_unit(client, token):
    admin_headers = auth(token)
    product_id = make_product(client, token, stock=1)
    tokens = []
    for number in (1, 2):
        email = f"qa-staff-{number}@example.com"
        registered = client.post("/api/auth/register", json={"email": email, "full_name": f"QA Staff {number}", "password": "qa-password-123"})
        assert registered.status_code == 201 and registered.json()["role"] == "STAFF"
        tokens.append(client.post("/api/auth/login", json={"email": email, "password": "qa-password-123"}).json()["access_token"])
    barrier = threading.Barrier(2)
    def buy(index):
        barrier.wait(timeout=10)
        return make_order(client, {**auth(tokens[index]), "Idempotency-Key": f"qa-last-unit-{index}"}, product_id, f"qa-last-unit-{index}")
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(buy, [0, 1]))
    snapshot = db_snapshot()
    statuses = sorted(response.status_code for response in responses)
    assert statuses == [201, 409]
    assert snapshot["orders"] == snapshot["items"] == 1
    assert snapshot["stock"] == 0
    assert snapshot["negative_stock_rows"] == 0 and snapshot["order_movement_delta"] == -1
    print("EVIDENCE different_users_last_unit", json.dumps({"distinct_users": 2, "initial_stock": 1, "responses": statuses, "db": snapshot}))


def test_evidence_rollback_and_cancellation_are_atomic(client, token):
    from sqlalchemy import event
    from sqlalchemy.orm import Session as BaseSession

    headers = auth(token)
    product_id = make_product(client, token, stock=3)
    def fail_inventory_movement(session, _flush_context, _instances):
        if any(isinstance(row, InventoryMovement) and row.reason == "ORDER" for row in session.new):
            raise RuntimeError("sanitized QA injected failure")
    event.listen(BaseSession, "before_flush", fail_inventory_movement)
    try:
        failed = make_order(client, headers, product_id, "qa-rollback-order")
    finally:
        event.remove(BaseSession, "before_flush", fail_inventory_movement)
    after_failure = db_snapshot()
    assert failed.status_code == 500
    assert after_failure["orders"] == after_failure["items"] == after_failure["payments"] == after_failure["idempotency_records"] == 0
    assert after_failure["movements"] == 1 and after_failure["stock"] == 3

    created = make_order(client, headers, product_id, "qa-cancel-order")
    canceled = client.post(f"/api/orders/{created.json()['id']}/cancel", headers=headers)
    duplicate_cancel = client.post(f"/api/orders/{created.json()['id']}/cancel", headers=headers)
    after_cancel = db_snapshot()
    assert canceled.status_code == 200 and duplicate_cancel.status_code == 409
    assert after_cancel["stock"] == 3 and after_cancel["orders"] == after_cancel["items"] == 1
    assert after_cancel["movements"] == 3  # initial stock, reservation, one cancellation reversal
    assert after_cancel["order_statuses"] == ["CANCELLED"]

    pending_order = make_order(client, headers, product_id, "qa-pending-cancel-order").json()
    pending_payment = client.post("/api/payments", headers={**headers, "Idempotency-Key": "qa-pending-cancel-payment"}, json={"order_id": pending_order["id"], "timeout": True})
    blocked_cancel = client.post(f"/api/orders/{pending_order['id']}/cancel", headers=headers)
    after_pending = db_snapshot()
    assert pending_payment.status_code == 201 and pending_payment.json()["status"] == "PENDING"
    assert blocked_cancel.status_code == 409 and after_pending["stock"] == 2
    assert after_pending["payment_statuses"] == ["PENDING"]
    assert after_pending["negative_stock_rows"] == 0 and after_pending["order_movement_delta"] == -2
    print("EVIDENCE rollback_cancel", json.dumps({"failed_order_status": failed.status_code, "after_rollback": after_failure, "cancel_status": canceled.status_code, "duplicate_cancel_status": duplicate_cancel.status_code, "after_cancel": after_cancel, "pending_cancel_status": blocked_cancel.status_code, "after_pending": after_pending}))


def test_evidence_authorization_and_production_secret_validation(client, token, monkeypatch):
    admin_headers = auth(token)
    staff_email = "qa-security@example.com"
    registered = client.post("/api/auth/register", json={"email": staff_email, "full_name": "QA Security", "password": "qa-password-123"})
    staff_token = client.post("/api/auth/login", json={"email": staff_email, "password": "qa-password-123"}).json()["access_token"]
    staff_headers = auth(staff_token)
    staff_admin_list = client.get("/api/users", headers=staff_headers)
    admin_list = client.get("/api/users", headers=admin_headers)
    no_token = client.get("/api/users")
    invalid_token = client.get("/api/users", headers={"Authorization": "Bearer invalid-sanitized-token"})
    staff_catalog_write = client.post("/api/products", headers=staff_headers, json={"sku": "DENIED", "name": "Denied", "price": "1.00"})
    assert registered.status_code == 201 and registered.json()["role"] == "STAFF"
    assert staff_admin_list.status_code == 403 and staff_catalog_write.status_code == 403
    assert admin_list.status_code == 200 and no_token.status_code == invalid_token.status_code == 401
    missing_secret_rejected = False
    short_secret_rejected = False
    monkeypatch.delenv("JWT_SECRET", raising=False)
    try:
        Settings(_env_file=None, app_environment="production")
    except (ValueError, ValidationError):
        missing_secret_rejected = True
    try:
        Settings(_env_file=None, app_environment="production", jwt_secret="too-short")
    except (ValueError, ValidationError):
        short_secret_rejected = True
    assert missing_secret_rejected and short_secret_rejected
    print("EVIDENCE security", json.dumps({"public_registration": registered.json()["role"], "missing_token": no_token.status_code, "invalid_token": invalid_token.status_code, "staff_users_endpoint": staff_admin_list.status_code, "staff_product_write": staff_catalog_write.status_code, "admin_users_endpoint": admin_list.status_code, "missing_production_secret_rejected": missing_secret_rejected, "short_production_secret_rejected": short_secret_rejected}))
