import hashlib
import json
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload
from app.models import (
    Product,
    Inventory,
    InventoryMovement,
    Order,
    OrderItem,
    IdempotencyRecord,
)
from app.schemas.api import OrderIn


def request_hash(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def create_order(
    db: Session, payload: OrderIn, key: str, actor_id: int
) -> tuple[Order, bool]:
    if not key or len(key) > 128:
        raise HTTPException(400, "A valid Idempotency-Key header is required")
    canonical = payload.model_dump(mode="json")
    digest = request_hash(canonical)
    # Serialize requests sharing a key in PostgreSQL. The unique record remains the durable guard.
    if db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
            {"lock_key": f"order:{actor_id}:{key}"},
        )
    scope = f"order:{actor_id}"
    record = db.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.scope == scope, IdempotencyRecord.key == key
        )
    )
    if record:
        if record.request_hash != digest:
            raise HTTPException(
                409, "Idempotency-Key was already used with a different request"
            )
        result = db.scalar(
            select(Order)
            .options(selectinload(Order.items))
            .where(Order.id == int(record.response_json))
        )
        if result:
            return result, True
        raise HTTPException(409, "Previous request is still being processed")

    # Aggregate duplicate product lines, then lock rows in a stable order to reduce deadlocks.
    requested: dict[int, int] = {}
    for line in payload.items:
        requested[line.product_id] = requested.get(line.product_id, 0) + line.quantity
    products = {}
    inventories = {}
    for pid in sorted(requested):
        product = db.scalar(
            select(Product).where(Product.id == pid, Product.is_active.is_(True))
        )
        inventory = db.scalar(
            select(Inventory).where(Inventory.product_id == pid).with_for_update()
        )
        if not product or not inventory:
            raise HTTPException(404, f"Product {pid} not found")
        if inventory.quantity < requested[pid]:
            raise HTTPException(409, f"Insufficient stock for {product.sku}")
        products[pid], inventories[pid] = product, inventory

    total = sum(
        (products[pid].price * quantity for pid, quantity in requested.items()),
        Decimal("0.00"),
    )
    order = Order(
        customer_name=payload.customer_name,
        status="PENDING",
        total=total,
        created_by=actor_id,
    )
    db.add(order)
    db.flush()
    for pid, quantity in requested.items():
        product, inventory = products[pid], inventories[pid]
        inventory.quantity -= quantity
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=pid,
                sku_snapshot=product.sku,
                name_snapshot=product.name,
                unit_price=product.price,
                quantity=quantity,
            )
        )
        db.add(
            InventoryMovement(
                product_id=pid,
                order_id=order.id,
                actor_id=actor_id,
                quantity_delta=-quantity,
                reason="ORDER",
            )
        )
    db.add(
        IdempotencyRecord(
            scope=scope, key=key, request_hash=digest, response_json=str(order.id)
        )
    )
    db.commit()
    db.refresh(order)
    return order, False
