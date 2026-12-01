"""Esquemas HTTP del módulo de mesas y comandas."""
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.tables.domain.entities import Order


class TableIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    seats: int | None = Field(default=None, ge=1, le=100)
    location_id: UUID | None = None  # sede; si el usuario tiene una asignada, se usa esa


class TableOut(BaseModel):
    id: UUID
    name: str
    seats: int | None
    location_id: UUID | None
    location_name: str | None = None
    status: str = "AVAILABLE"  # AVAILABLE (disponible) | OCCUPIED (ocupada) | BILLING (por cobrar)
    order_id: UUID | None = None  # comanda activa
    opened_at: datetime | None = None
    items_count: int = 0
    total: Decimal = Decimal(0)


class ItemIn(BaseModel):
    product_id: UUID
    quantity: int = Field(default=1, ge=1, le=1000)
    unit_price: Decimal | None = Field(default=None, ge=0)  # vacío = precio vigente del producto
    notes: str | None = Field(default=None, max_length=200)


class ItemUpdate(BaseModel):
    quantity: int | None = Field(default=None, ge=1, le=1000)
    notes: str | None = Field(default=None, max_length=200)


class CloseIn(BaseModel):
    sale_date: date | None = None  # fecha de las ventas; vacío = hoy (servidor)


class OrderItemOut(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    quantity: int
    unit_price: Decimal
    subtotal: Decimal
    notes: str | None
    is_composite: bool = False


class OrderOut(BaseModel):
    id: UUID
    table_id: UUID
    table_name: str
    location_id: UUID | None
    status: str  # OPEN | BILLING | CLOSED | CANCELLED
    opened_at: datetime
    closed_at: datetime | None
    items: list[OrderItemOut]
    items_count: int
    total: Decimal
    sale_date: date | None = None  # solo al cerrar
    sales_count: int = 0  # ventas generadas al cerrar

    @classmethod
    def of(cls, order: Order) -> "OrderOut":
        items = [OrderItemOut(**item.__dict__, subtotal=item.subtotal) for item in order.items]
        return cls(
            **{k: v for k, v in order.__dict__.items() if k not in ("items", "business_id")},
            items=items,
            items_count=sum(i.quantity for i in order.items),
            total=sum((i.subtotal for i in order.items), Decimal(0)),
        )
