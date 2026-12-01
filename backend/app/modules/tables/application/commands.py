"""Comandos del módulo de mesas y comandas. `actor` es el usuario autenticado: los permisos
(administrador, sede asignada) se validan en los handlers."""
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.shared.api.dependencies import CurrentUser
from app.shared.application.cqrs import Command


@dataclass
class SaveTableCommand(Command):
    actor: CurrentUser
    name: str
    seats: int | None = None
    location_id: UUID | None = None
    table_id: UUID | None = None  # None = crear


@dataclass
class AddItemCommand(Command):
    actor: CurrentUser
    order_id: UUID
    product_id: UUID
    quantity: int
    unit_price: Decimal | None = None  # None = precio vigente del producto (incluye su descuento)
    notes: str | None = None


@dataclass
class UpdateItemCommand(Command):
    actor: CurrentUser
    order_id: UUID
    item_id: UUID
    changes: dict = field(default_factory=dict)  # quantity y/o notes


@dataclass
class CloseOrderCommand(Command):
    actor: CurrentUser
    order_id: UUID
    sale_date: date
