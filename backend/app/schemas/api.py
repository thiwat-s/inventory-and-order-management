from decimal import Decimal
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ProductIn(BaseModel):
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    category: str = "General"
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2, description="Unit price in Thai baht (THB)")
    initial_stock: int = Field(default=0, ge=0)
    is_active: bool | None = None


class ProductOut(BaseModel):
    id: int
    sku: str
    name: str
    description: str
    category: str
    price: Decimal
    is_active: bool
    model_config = ConfigDict(from_attributes=True)


class OrderLineIn(BaseModel):
    product_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=10000)


class OrderIn(BaseModel):
    customer_name: str = Field(min_length=1, max_length=160)
    items: list[OrderLineIn] = Field(min_length=1)


class StockIn(BaseModel):
    product_id: int
    quantity: int = Field(gt=0)


class PaymentIn(BaseModel):
    order_id: int = Field(gt=0)
    success: bool = True
    timeout: bool = False


class PaymentReconcileIn(BaseModel):
    success: bool
