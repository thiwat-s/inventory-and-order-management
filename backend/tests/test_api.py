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
    client.post(
        "/api/auth/register",
        json={
            "email": "staff2@example.com",
            "full_name": "Staff 2",
            "password": "password123",
        },
    )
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
