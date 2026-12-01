"""Puerto del repositorio de mesas y comandas."""
from __future__ import annotations

from decimal import Decimal
from typing import Protocol
from uuid import UUID

from app.modules.tables.domain.entities import DiningTable, Order, TableView


class TableRepository(Protocol):
    # Mesas
    async def list_tables(self, business_id: UUID, *, location_id: UUID | None = None) -> list[TableView]: ...

    async def get_table(self, business_id: UUID, table_id: UUID) -> DiningTable | None: ...

    async def name_taken(
        self, business_id: UUID, location_id: UUID | None, name: str, *, exclude: UUID | None = None
    ) -> bool: ...

    async def save_table(self, business_id: UUID, table_id: UUID | None, data: dict) -> DiningTable: ...

    async def deactivate_table(self, business_id: UUID, table_id: UUID) -> None: ...

    # Comandas
    async def active_order_id(self, business_id: UUID, table_id: UUID) -> UUID | None: ...

    async def open_order(self, business_id: UUID, table_id: UUID, opened_by: UUID) -> UUID | None:
        """None si la mesa ya tiene una comanda activa (índice único)."""

    async def get_order(self, business_id: UUID, order_id: UUID, *, lock: bool = False) -> Order | None:
        """Comanda con sus líneas. `lock` bloquea la fila (SELECT ... FOR UPDATE) hasta el commit."""

    async def set_status(self, order_id: UUID, status: str, *, closed_by: UUID | None = None) -> None: ...

    # Líneas
    async def add_item(
        self,
        *,
        business_id: UUID,
        order_id: UUID,
        product_id: UUID,
        quantity: int,
        unit_price: Decimal,
        notes: str | None,
        created_by: UUID,
    ) -> UUID: ...

    async def update_item(self, order_id: UUID, item_id: UUID, changes: dict) -> None: ...

    async def delete_item(self, order_id: UUID, item_id: UUID) -> None: ...
