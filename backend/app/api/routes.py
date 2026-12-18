from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException, Query, Header, Response
from sqlalchemy import select, func, text
from sqlalchemy.orm import Session, selectinload
from app.api.deps import current_user, admin_user
from app.core.security import hash_password, verify_password, create_access_token
from app.database.session import get_db
from app.models import (
    User,
    Product,
    Inventory,
    InventoryMovement,
    Order,
    OrderItem,
    Payment,
    IdempotencyRecord,
)
from app.schemas.api import (
    RegisterIn,
    LoginIn,
    TokenOut,
    ProductIn,
    OrderIn,
    StockIn,
    PaymentIn,
)
from app.services.orders import create_order

router = APIRouter()


@router.post("/auth/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    # Prevent two simultaneous first signups from both becoming administrators.
    if db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext('stockflow-user-bootstrap'))")
        )
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(409, "Email already registered")
    # First registered account bootstraps the workspace as admin; later signups are staff.
    role = "ADMIN" if (db.scalar(select(func.count(User.id))) or 0) == 0 else "STAFF"
    user = User(
        email=body.email.lower(),
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"id": user.id, "email": user.email, "role": user.role}


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_access_token(str(user.id), user.role)}


@router.get("/auth/me")
def me(user: User = Depends(current_user)):
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
    }


@router.get("/products")
def products(
    q: str = "",
    category: str | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    response: Response = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = select(Product).where(Product.is_active.is_(True))
    if q:
        stmt = stmt.where(Product.name.ilike(f"%{q}%") | Product.sku.ilike(f"%{q}%"))
    if category:
        stmt = stmt.where(Product.category == category)
    response.headers["X-Total-Count"] = str(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Product.id.desc()).offset((page - 1) * limit).limit(limit)
    ).all()
    return [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "description": p.description,
            "category": p.category,
            "price": p.price,
            "stock": p.inventory.quantity if p.inventory else 0,
        }
        for p in rows
    ]


@router.post("/products", status_code=201)
def add_product(
    body: ProductIn, db: Session = Depends(get_db), user: User = Depends(admin_user)
):
    if db.scalar(select(Product).where(Product.sku == body.sku)):
        raise HTTPException(409, "SKU already exists")
    p = Product(
        sku=body.sku,
        name=body.name,
        description=body.description,
        category=body.category,
        price=body.price,
    )
    db.add(p)
    db.flush()
    db.add(Inventory(product_id=p.id, quantity=body.initial_stock))
    if body.initial_stock:
        db.add(
            InventoryMovement(
                product_id=p.id,
                actor_id=user.id,
                quantity_delta=body.initial_stock,
                reason="INITIAL",
            )
        )
    db.commit()
    db.refresh(p)
    return {
        "id": p.id,
        "sku": p.sku,
        "name": p.name,
        "price": p.price,
        "stock": body.initial_stock,
    }


@router.patch("/products/{product_id}")
def update_product(
    product_id: int,
    body: ProductIn,
    db: Session = Depends(get_db),
    user: User = Depends(admin_user),
):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    duplicate = db.scalar(
        select(Product).where(Product.sku == body.sku, Product.id != product_id)
    )
    if duplicate:
        raise HTTPException(409, "SKU already exists")
    p.sku, p.name, p.description, p.category, p.price = (
        body.sku,
        body.name,
        body.description,
        body.category,
        body.price,
    )
    db.commit()
    return {"id": p.id, "sku": p.sku, "name": p.name, "price": p.price}


@router.delete("/products/{product_id}", status_code=204)
def deactivate_product(
    product_id: int, db: Session = Depends(get_db), user: User = Depends(admin_user)
):
    p = db.get(Product, product_id)
    if not p:
        raise HTTPException(404, "Product not found")
    p.is_active = False
    db.commit()


@router.get("/inventory")
def inventory(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.execute(select(Product, Inventory).join(Inventory)).all()
    return [
        {"product_id": p.id, "sku": p.sku, "name": p.name, "quantity": inv.quantity}
        for p, inv in rows
    ]


@router.post("/inventory/receive")
def receive_stock(
    body: StockIn, db: Session = Depends(get_db), user: User = Depends(admin_user)
):
    inv = db.scalar(
        select(Inventory)
        .where(Inventory.product_id == body.product_id)
        .with_for_update()
    )
    if not inv:
        raise HTTPException(404, "Inventory item not found")
    inv.quantity += body.quantity
    db.add(
        InventoryMovement(
            product_id=body.product_id,
            actor_id=user.id,
            quantity_delta=body.quantity,
            reason="RECEIVE",
        )
    )
    db.commit()
    return {"product_id": body.product_id, "quantity": inv.quantity}


@router.post("/inventory/adjust")
def adjust_stock(
    body: StockIn, db: Session = Depends(get_db), user: User = Depends(admin_user)
):
    inv = db.scalar(
        select(Inventory)
        .where(Inventory.product_id == body.product_id)
        .with_for_update()
    )
    if not inv:
        raise HTTPException(404, "Inventory item not found")
    if inv.quantity < body.quantity:
        raise HTTPException(409, "Adjustment would make stock negative")
    inv.quantity -= body.quantity
    db.add(
        InventoryMovement(
            product_id=body.product_id,
            actor_id=user.id,
            quantity_delta=-body.quantity,
            reason="ADJUST",
        )
    )
    db.commit()
    return {"product_id": body.product_id, "quantity": inv.quantity}


@router.get("/inventory/movements")
def stock_history(
    product_id: int | None = None,
    page: int = Query(1, ge=1),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = select(InventoryMovement).order_by(InventoryMovement.created_at.desc())
    if product_id:
        stmt = stmt.where(InventoryMovement.product_id == product_id)
    rows = db.scalars(stmt.offset((page - 1) * limit).limit(limit)).all()
    return [
        {
            "id": m.id,
            "product_id": m.product_id,
            "order_id": m.order_id,
            "delta": m.quantity_delta,
            "reason": m.reason,
            "created_at": m.created_at,
        }
        for m in rows
    ]


@router.post("/orders", status_code=201)
def new_order(
    body: OrderIn,
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if not idempotency_key:
        raise HTTPException(400, "Idempotency-Key header is required")
    try:
        order, replayed = create_order(db, body, idempotency_key, user.id)
    except HTTPException:
        db.rollback()
        raise
    return {
        "id": order.id,
        "status": order.status,
        "total": order.total,
        "replayed": replayed,
        "items": [
            {
                "product_id": i.product_id,
                "name": i.name_snapshot,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
            }
            for i in order.items
        ],
    }


@router.get("/orders")
def orders(
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    response: Response = None,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    response.headers["X-Total-Count"] = str(db.scalar(select(func.count(Order.id))) or 0)
    rows = db.scalars(
        select(Order)
        .order_by(Order.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
    ).all()
    return [
        {
            "id": o.id,
            "customer_name": o.customer_name,
            "status": o.status,
            "total": o.total,
            "created_at": o.created_at,
        }
        for o in rows
    ]


@router.get("/orders/{order_id}")
def order_detail(
    order_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    o = db.scalar(
        select(Order).options(selectinload(Order.items)).where(Order.id == order_id)
    )
    if not o:
        raise HTTPException(404, "Order not found")
    return {
        "id": o.id,
        "customer_name": o.customer_name,
        "status": o.status,
        "total": o.total,
        "items": [
            {
                "product_id": i.product_id,
                "sku": i.sku_snapshot,
                "name": i.name_snapshot,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
            }
            for i in o.items
        ],
    }


@router.post("/orders/{order_id}/cancel")
def cancel_order(
    order_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    o = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id)
        .with_for_update()
    )
    if not o:
        raise HTTPException(404, "Order not found")
    if o.status not in ("PENDING", "CONFIRMED"):
        raise HTTPException(409, "Order cannot be cancelled in its current status")
    for item in sorted(o.items, key=lambda row: row.product_id):
        inv = db.scalar(
            select(Inventory)
            .where(Inventory.product_id == item.product_id)
            .with_for_update()
        )
        inv.quantity += item.quantity
        db.add(
            InventoryMovement(
                product_id=item.product_id,
                order_id=o.id,
                actor_id=user.id,
                quantity_delta=item.quantity,
                reason="CANCEL",
            )
        )
    o.status = "CANCELLED"
    db.commit()
    return {"id": o.id, "status": o.status}


@router.post("/orders/{order_id}/confirm")
def confirm_order(
    order_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)
):
    o = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if not o:
        raise HTTPException(404, "Order not found")
    if o.status != "PENDING":
        raise HTTPException(409, "Only pending orders can be confirmed")
    o.status = "CONFIRMED"
    db.commit()
    return {"id": o.id, "status": o.status}


@router.post("/payments", status_code=201)
def pay(
    body: PaymentIn,
    key: str | None = Header(None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if not key:
        raise HTTPException(400, "Idempotency-Key header is required")
    digest = f"{body.order_id}:{body.success}"
    if db.bind.dialect.name == "postgresql":
        from sqlalchemy import text

        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"payment:{key}"}
        )
    existing = db.scalar(select(Payment).where(Payment.idempotency_key == key))
    if existing:
        if (
            existing.order_id != body.order_id
            or (existing.status == "SUCCEEDED") != body.success
        ):
            raise HTTPException(
                409, "Idempotency-Key was already used with a different request"
            )
        return {
            "id": existing.id,
            "order_id": existing.order_id,
            "status": existing.status,
            "replayed": True,
        }
    o = db.scalar(select(Order).where(Order.id == body.order_id).with_for_update())
    if not o:
        raise HTTPException(404, "Order not found")
    if o.status not in ("PENDING", "CONFIRMED"):
        raise HTTPException(409, "Order is not payable")
    payment = Payment(
        order_id=o.id,
        amount=o.total,
        status="SUCCEEDED" if body.success else "FAILED",
        idempotency_key=key,
    )
    db.add(payment)
    if body.success:
        o.status = "PAID"
    db.commit()
    db.refresh(payment)
    return {
        "id": payment.id,
        "order_id": o.id,
        "status": payment.status,
        "replayed": False,
    }


@router.get("/payments")
def payments(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(
        select(Payment).order_by(Payment.created_at.desc()).limit(100)
    ).all()
    return [
        {
            "id": p.id,
            "order_id": p.order_id,
            "amount": p.amount,
            "status": p.status,
            "created_at": p.created_at,
        }
        for p in rows
    ]


@router.get("/users")
def users(db: Session = Depends(get_db), user: User = Depends(admin_user)):
    rows = db.scalars(select(User).order_by(User.id)).all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "is_active": u.is_active,
        }
        for u in rows
    ]


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    total_products = (
        db.scalar(select(func.count(Product.id)).where(Product.is_active.is_(True)))
        or 0
    )
    total_orders = db.scalar(select(func.count(Order.id))) or 0
    revenue = db.scalar(
        select(func.coalesce(func.sum(Payment.amount), 0)).where(
            Payment.status == "SUCCEEDED"
        )
    ) or Decimal("0.00")
    low = db.execute(
        select(Product, Inventory)
        .join(Inventory)
        .where(Inventory.quantity <= 5)
        .order_by(Inventory.quantity)
        .limit(10)
    ).all()
    recent = db.scalars(select(Order).order_by(Order.created_at.desc()).limit(5)).all()
    return {
        "total_products": total_products,
        "total_orders": total_orders,
        "revenue": revenue,
        "low_stock": [
            {"id": p.id, "name": p.name, "quantity": i.quantity} for p, i in low
        ],
        "recent_orders": [
            {
                "id": o.id,
                "customer_name": o.customer_name,
                "status": o.status,
                "total": o.total,
            }
            for o in recent
        ],
    }
