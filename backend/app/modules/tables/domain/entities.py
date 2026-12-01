"""Entidades del dominio de mesas y comandas."""
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID


@dataclass
class DiningTable:
    id: UUID
    business_id: UUID
    name: str
    seats: int | None
    location_id: UUID | None
    is_active: bool = True


@dataclass
class TableView:
    """Mesa con su estado derivado y el resumen de la comanda activa (vista de mesas)."""

    id: UUID
    name: str
    seats: int | None
    location_id: UUID | None
    location_name: str | None
    status: str  # AVAILABLE | OCCUPIED | BILLING
    order_id: UUID | None = None
    opened_at: datetime | None = None
    items_count: int = 0
    total: Decimal = Decimal(0)


@dataclass
class OrderItem:
    id: UUID
    product_id: UUID
    product_name: str
    quantity: int
    unit_price: Decimal
    notes: str | None = None
    is_composite: bool = False

    @property
    def subtotal(self) -> Decimal:
        return self.unit_price * self.quantity


@dataclass
class Order:
    id: UUID
    business_id: UUID
    table_id: UUID
    table_name: str
    location_id: UUID | None
    status: str  # OPEN | BILLING | CLOSED | CANCELLED
    opened_at: datetime
    closed_at: datetime | None = None
    items: list[OrderItem] = field(default_factory=list)
    sale_date: date | None = None  # fecha de las ventas generadas al cerrar
    sales_count: int = 0  # ventas generadas al cerrar
