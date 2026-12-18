"""Add repeatable sample products and orders for trying the dashboard pagination."""

from decimal import Decimal

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models import IdempotencyRecord, Inventory, InventoryMovement, Order, Payment, Product, User
from app.schemas.api import OrderIn, OrderLineIn
from app.services.orders import create_order


PRODUCT_COUNT = 50
ORDER_COUNT = 45


def seed_demo_data() -> tuple[int, int]:
    db = SessionLocal()
    try:
        admin = db.scalar(select(User).where(User.role == "ADMIN").order_by(User.id))
        if admin is None:
            raise RuntimeError("Create the first admin account before seeding demo data.")

        for number in range(1, PRODUCT_COUNT + 1):
            sku = f"DEMO-PAGE-{number:03d}"
            product = db.scalar(select(Product).where(Product.sku == sku))
            if product is not None:
                continue
            product = Product(
                sku=sku,
                name=f"Sample product {number:03d}",
                description="Pagination demo item",
                category=f"Sample category {(number - 1) % 5 + 1}",
                price=Decimal("99.00") + Decimal(number * 7),
            )
            db.add(product)
            db.flush()
            db.add(Inventory(product_id=product.id, quantity=100))
            db.add(
                InventoryMovement(
                    product_id=product.id,
                    actor_id=admin.id,
                    quantity_delta=100,
                    reason="INITIAL",
                )
            )
        db.commit()

        demo_products = db.scalars(
            select(Product)
            .where(Product.sku.like("DEMO-PAGE-%"))
            .order_by(Product.sku)
        ).all()
        created_orders = 0
        for number in range(1, ORDER_COUNT + 1):
            key = f"pagination-demo-order-{number:03d}"
            scope = f"order:{admin.id}"
            already_seeded = db.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.scope == scope,
                    IdempotencyRecord.key == key,
                )
            )
            if already_seeded:
                continue

            first = demo_products[(number * 7 - 1) % len(demo_products)]
            lines = [OrderLineIn(product_id=first.id, quantity=(number % 3) + 1)]
            if number % 3 == 0:
                second = demo_products[(number * 11) % len(demo_products)]
                lines.append(OrderLineIn(product_id=second.id, quantity=1))
            order, _ = create_order(
                db,
                OrderIn(
                    customer_name=f"Sample customer {(number - 1) % 18 + 1:02d}",
                    items=lines,
                ),
                key,
                admin.id,
            )

            # Include a few different lifecycle states so the order table looks realistic.
            if number % 5 == 0:
                order.status = "CONFIRMED"
                db.commit()
            elif number % 4 == 0:
                order.status = "PAID"
                db.add(
                    Payment(
                        order_id=order.id,
                        amount=order.total,
                        status="SUCCEEDED",
                        idempotency_key=f"pagination-demo-payment-{number:03d}",
                    )
                )
                db.commit()
            created_orders += 1

        return PRODUCT_COUNT, created_orders
    finally:
        db.close()


if __name__ == "__main__":
    products, orders = seed_demo_data()
    print(f"Demo data ready: {PRODUCT_COUNT} products; {ORDER_COUNT} seeded orders; {orders} created this run.")
