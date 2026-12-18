import pytest


@pytest.fixture
def headers(token):
    return {"Authorization": f"Bearer {token}"}


def product(client, token, stock=3):
    return client.post(
        "/api/products",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "sku": "SKU-1",
            "name": "Widget",
            "category": "Tools",
            "price": "12.50",
            "initial_stock": stock,
        },
    )


def test_auth_required(client):
    assert client.get("/api/products").status_code == 401


def test_order_success_and_inventory_deducted(client, token, headers):
    p = product(client, token)
    assert p.status_code == 201
    pid = p.json()["id"]
    r = client.post(
        "/api/orders",
        headers={**headers, "Idempotency-Key": "order-1"},
        json={"customer_name": "Aum", "items": [{"product_id": pid, "quantity": 2}]},
    )
    assert r.status_code == 201 and float(r.json()["total"]) == 25.00
    assert client.get("/api/inventory", headers=headers).json()[0]["quantity"] == 1


def test_insufficient_stock_and_same_key_replay(client, token, headers):
    p = product(client, token, stock=1)
    pid = p.json()["id"]
    payload = {"customer_name": "Aum", "items": [{"product_id": pid, "quantity": 2}]}
    assert (
        client.post(
            "/api/orders",
            headers={**headers, "Idempotency-Key": "no-stock"},
            json=payload,
        ).status_code
        == 409
    )
    valid = {"customer_name": "Aum", "items": [{"product_id": pid, "quantity": 1}]}
    h = {**headers, "Idempotency-Key": "replay"}
    first = client.post("/api/orders", headers=h, json=valid)
    second = client.post("/api/orders", headers=h, json=valid)
    assert (
        first.status_code == second.status_code == 201
        and second.json()["replayed"] is True
    )
    altered = {"customer_name": "Other", "items": [{"product_id": pid, "quantity": 1}]}
    assert client.post("/api/orders", headers=h, json=altered).status_code == 409


def test_cancel_restores_stock_and_payment_idempotency(client, token, headers):
    p = product(client, token, stock=2)
    pid = p.json()["id"]
    created = client.post(
        "/api/orders",
        headers={**headers, "Idempotency-Key": "cancel-order"},
        json={"customer_name": "Aum", "items": [{"product_id": pid, "quantity": 1}]},
    )
    oid = created.json()["id"]
    assert client.post(f"/api/orders/{oid}/cancel", headers=headers).status_code == 200
    assert client.get("/api/inventory", headers=headers).json()[0]["quantity"] == 2
    order = client.post(
        "/api/orders",
        headers={**headers, "Idempotency-Key": "pay-order"},
        json={"customer_name": "Aum", "items": [{"product_id": pid, "quantity": 1}]},
    ).json()
    payheaders = {**headers, "Idempotency-Key": "pay-1"}
    body = {"order_id": order["id"], "success": True}
    assert (
        client.post("/api/payments", headers=payheaders, json=body).status_code == 201
    )
    assert (
        client.post("/api/payments", headers=payheaders, json=body).json()["replayed"]
        is True
    )


def test_role_restriction(client, token):
    registration = client.post(
        "/api/auth/register",
        json={
            "email": "staff2@example.com",
            "full_name": "Staff 2",
            "password": "password123",
        },
    )
    assert registration.status_code == 201
    assert registration.json()["role"] == "STAFF"
    staff = client.post(
        "/api/auth/login",
        json={"email": "staff2@example.com", "password": "password123"},
    ).json()["access_token"]
    assert (
        client.post(
            "/api/products",
            headers={"Authorization": f"Bearer {staff}"},
            json={"sku": "NO", "name": "No", "price": "1.00"},
        ).status_code
        == 403
    )
    assert client.get("/api/products", headers={"Authorization": f"Bearer {staff}"}, params={"include_inactive": True}).status_code == 403


def test_product_status_can_be_changed_and_inactive_products_filtered(client, token, headers):
    created = product(client, token)
    pid = created.json()["id"]
    assert client.delete(f"/api/products/{pid}", headers=headers).status_code == 204
    assert client.get("/api/products", headers=headers).json() == []
    inactive = client.get("/api/products", headers=headers, params={"include_inactive": True})
    assert inactive.status_code == 200 and inactive.json()[0]["is_active"] is False
    restored = client.patch(f"/api/products/{pid}", headers=headers, json={
        "sku": "SKU-1", "name": "Widget", "category": "Tools", "price": "12.50", "is_active": True
    })
    assert restored.status_code == 200
    assert client.get("/api/products", headers=headers).json()[0]["is_active"] is True


def test_invalid_product_does_not_create_order(client, token, headers):
    response = client.post("/api/orders", headers={**headers, "Idempotency-Key": "missing-product"}, json={
        "customer_name": "Buyer", "items": [{"product_id": 999999, "quantity": 1}]
    })
    assert response.status_code == 404
    assert client.get("/api/orders", headers=headers).json() == []


def test_payment_timeout_is_reconciled_without_duplicate_attempt(client, token, headers):
    p = product(client, token, stock=2)
    order = client.post("/api/orders", headers={**headers, "Idempotency-Key": "timeout-order"}, json={
        "customer_name": "Buyer", "items": [{"product_id": p.json()["id"], "quantity": 1}]
    }).json()
    pay_headers = {**headers, "Idempotency-Key": "timeout-payment"}
    response = client.post("/api/payments", headers=pay_headers, json={"order_id": order["id"], "timeout": True})
    assert response.status_code == 201 and response.json()["status"] == "PENDING"
    assert client.post("/api/payments", headers=pay_headers, json={"order_id": order["id"], "timeout": True}).json()["replayed"] is True
    assert client.post(f"/api/orders/{order['id']}/cancel", headers=headers).status_code == 409
    assert client.post(f"/api/payments/{response.json()['id']}/reconcile", headers=headers, json={"success": True}).json()["status"] == "SUCCEEDED"
    assert client.post(f"/api/payments/{response.json()['id']}/reconcile", headers=headers, json={"success": True}).json()["replayed"] is True
    assert client.get(f"/api/orders/{order['id']}", headers=headers).json()["status"] == "PAID"


def test_concurrent_duplicate_payment_is_idempotent(client, token, headers):
    import concurrent.futures

    p = product(client, token, stock=2)
    order = client.post("/api/orders", headers={**headers, "Idempotency-Key": "concurrent-pay-order"}, json={
        "customer_name": "Buyer", "items": [{"product_id": p.json()["id"], "quantity": 1}]
    }).json()
    payment_headers = {**headers, "Idempotency-Key": "concurrent-pay-key"}

    def pay(_):
        return client.post("/api/payments", headers=payment_headers, json={"order_id": order["id"], "success": True})

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(pay, [0, 1]))
    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert sorted(response.json()["replayed"] for response in responses) == [False, True]


def test_order_failure_rolls_back_all_writes(client, token, headers):
    from sqlalchemy import event
    from sqlalchemy.orm import Session
    from app.models import InventoryMovement

    p = product(client, token, stock=2)
    pid = p.json()["id"]

    def fail_order_movement(session, flush_context, instances):
        if any(
            isinstance(obj, InventoryMovement) and obj.reason == "ORDER"
            for obj in session.new
        ):
            raise RuntimeError("simulated movement write failure")

    event.listen(Session, "before_flush", fail_order_movement)
    try:
        response = client.post(
            "/api/orders",
            headers={**headers, "Idempotency-Key": "rollback-order"},
            json={
                "customer_name": "Aum",
                "items": [{"product_id": pid, "quantity": 1}],
            },
        )
    finally:
        event.remove(Session, "before_flush", fail_order_movement)
    assert response.status_code == 500
    assert client.get("/api/inventory", headers=headers).json()[0]["quantity"] == 2
    assert client.get("/api/orders", headers=headers).json() == []


@pytest.mark.skipif(
    not __import__("os").getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to PostgreSQL to run concurrent lock test",
)
def test_concurrent_last_unit_postgres(client, token, headers):
    import concurrent.futures

    p = product(client, token, stock=1)
    pid = p.json()["id"]

    def buy(key):
        return client.post(
            "/api/orders",
            headers={**headers, "Idempotency-Key": key},
            json={
                "customer_name": "Buyer",
                "items": [{"product_id": pid, "quantity": 1}],
            },
        ).status_code

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        codes = list(pool.map(buy, ["race-a", "race-b"]))
    assert sorted(codes) == [201, 409]


@pytest.mark.skipif(
    not __import__("os").getenv("TEST_DATABASE_URL"),
    reason="Set TEST_DATABASE_URL to PostgreSQL to run advisory-lock test",
)
def test_concurrent_same_idempotency_key_returns_same_order(client, token, headers):
    import concurrent.futures

    p = product(client, token, stock=2)
    pid = p.json()["id"]

    def submit(_):
        return client.post(
            "/api/orders",
            headers={**headers, "Idempotency-Key": "same-key-race"},
            json={
                "customer_name": "Buyer",
                "items": [{"product_id": pid, "quantity": 1}],
            },
        )

    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        responses = list(pool.map(submit, [0, 1]))
    assert [response.status_code for response in responses] == [201, 201]
    assert responses[0].json()["id"] == responses[1].json()["id"]
    assert sorted(
        [responses[0].json()["replayed"], responses[1].json()["replayed"]]
    ) == [False, True]
    assert client.get("/api/inventory", headers=headers).json()[0]["quantity"] == 1
