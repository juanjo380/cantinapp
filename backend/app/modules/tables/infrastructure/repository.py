"""Adaptador SQLAlchemy del repositorio de mesas y comandas."""
from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.business.infrastructure.models import LocationRecord
from app.modules.products.infrastructure.models import ProductRecord
from app.modules.tables.domain import policy
from app.modules.tables.domain.entities import DiningTable, Order, OrderItem, TableView
from app.modules.tables.domain.repository import TableRepository
from app.modules.tables.infrastructure.models import (
    DiningTableRecord,
    OrderItemRecord,
    OrderRecord,
)


def _to_table(record: DiningTableRecord) -> DiningTable:
    return DiningTable(
        id=record.id,
        business_id=record.business_id,
        name=record.name,
        seats=record.seats,
        location_id=record.location_id,
        is_active=record.is_active,
    )


class SqlTableRepository(TableRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    # ------------------------------------------------------------------ mesas
    async def list_tables(self, business_id: UUID, *, location_id: UUID | None = None) -> list[TableView]:
        active = (
            select(OrderRecord.id, OrderRecord.table_id, OrderRecord.status, OrderRecord.opened_at)
            .where(OrderRecord.business_id == business_id, OrderRecord.status.in_(policy.ACTIVE))
            .subquery()
        )
        conditions = [DiningTableRecord.business_id == business_id, DiningTableRecord.is_active]
        if location_id:
            conditions.append(DiningTableRecord.location_id == location_id)
        stmt = (
            select(
                DiningTableRecord.id,
                DiningTableRecord.name,
                DiningTableRecord.seats,
                DiningTableRecord.location_id,
                LocationRecord.name.label("location_name"),
                active.c.id.label("order_id"),
                active.c.status.label("order_status"),
                active.c.opened_at,
                func.coalesce(func.sum(OrderItemRecord.quantity), 0).label("items_count"),
                func.coalesce(func.sum(OrderItemRecord.quantity * OrderItemRecord.unit_price), 0).label("total"),
            )
            .outerjoin(LocationRecord, LocationRecord.id == DiningTableRecord.location_id)
            .outerjoin(active, active.c.table_id == DiningTableRecord.id)
            .outerjoin(OrderItemRecord, OrderItemRecord.order_id == active.c.id)
            .where(*conditions)
            .group_by(
                DiningTableRecord.id,
                LocationRecord.name,
                active.c.id,
                active.c.status,
                active.c.opened_at,
            )
            # «Mesa 2» antes que «Mesa 10».
            .order_by(LocationRecord.name, func.length(DiningTableRecord.name), DiningTableRecord.name)
        )
        rows = (await self.session.execute(stmt)).mappings().all()
        return [
            TableView(
                id=r["id"],
                name=r["name"],
                seats=r["seats"],
                location_id=r["location_id"],
                location_name=r["location_name"],
                status=policy.table_status(r["order_status"]),
                order_id=r["order_id"],
                opened_at=r["opened_at"],
                items_count=int(r["items_count"]),
                total=Decimal(r["total"]),
            )
            for r in rows
        ]

    async def _table(self, business_id: UUID, table_id: UUID) -> DiningTableRecord | None:
        record = await self.session.get(DiningTableRecord, table_id)
        return record if record and record.business_id == business_id and record.is_active else None

    async def get_table(self, business_id: UUID, table_id: UUID) -> DiningTable | None:
        record = await self._table(business_id, table_id)
        return _to_table(record) if record else None

    async def name_taken(
        self, business_id: UUID, location_id: UUID | None, name: str, *, exclude: UUID | None = None
    ) -> bool:
        conditions = [
            DiningTableRecord.business_id == business_id,
            DiningTableRecord.is_active,
            func.lower(DiningTableRecord.name) == name.strip().lower(),
            DiningTableRecord.location_id == location_id
            if location_id
            else DiningTableRecord.location_id.is_(None),
        ]
        if exclude:
            conditions.append(DiningTableRecord.id != exclude)
        return bool(await self.session.scalar(select(func.count()).where(*conditions)))

    async def save_table(self, business_id: UUID, table_id: UUID | None, data: dict) -> DiningTable:
        record = await self._table(business_id, table_id) if table_id else None
        if record is None:
            record = DiningTableRecord(business_id=business_id)
            self.session.add(record)
        for key, value in data.items():
            setattr(record, key, value)
        await self.session.flush()
        return _to_table(record)

    async def deactivate_table(self, business_id: UUID, table_id: UUID) -> None:
        await self.session.execute(
            update(DiningTableRecord)
            .where(DiningTableRecord.business_id == business_id, DiningTableRecord.id == table_id)
            .values(is_active=False)
        )

    # --------------------------------------------------------------- comandas
    async def active_order_id(self, business_id: UUID, table_id: UUID) -> UUID | None:
        return await self.session.scalar(
            select(OrderRecord.id).where(
                OrderRecord.business_id == business_id,
                OrderRecord.table_id == table_id,
                OrderRecord.status.in_(policy.ACTIVE),
            )
        )

    async def open_order(self, business_id: UUID, table_id: UUID, opened_by: UUID) -> UUID | None:
        record = OrderRecord(business_id=business_id, table_id=table_id, status=policy.OPEN, opened_by=opened_by)
        try:
            async with self.session.begin_nested():
                self.session.add(record)
                await self.session.flush()
        except IntegrityError:  # ux_orders_table_active: otra persona la abrió al mismo tiempo
            return None
        return record.id

    async def get_order(self, business_id: UUID, order_id: UUID, *, lock: bool = False) -> Order | None:
        stmt = (
            select(OrderRecord, DiningTableRecord.name, DiningTableRecord.location_id)
            .join(DiningTableRecord, DiningTableRecord.id == OrderRecord.table_id)
            .where(OrderRecord.business_id == business_id, OrderRecord.id == order_id)
            # Relee de la BD: los UPDATE de esta misma transacción no deben dar datos viejos.
            .execution_options(populate_existing=True)
        )
        if lock:
            # Serializa cambios concurrentes sobre la misma comanda (dos cierres a la vez, etc.).
            stmt = stmt.with_for_update(of=OrderRecord)
        row = (await self.session.execute(stmt)).first()
        if row is None:
            return None
        record, table_name, location_id = row
        items = (
            await self.session.execute(
                select(OrderItemRecord, ProductRecord.name, ProductRecord.is_composite)
                .join(ProductRecord, ProductRecord.id == OrderItemRecord.product_id)
                .where(OrderItemRecord.order_id == order_id)
                .order_by(OrderItemRecord.created_at, OrderItemRecord.id)
                .execution_options(populate_existing=True)
            )
        ).all()
        return Order(
            id=record.id,
            business_id=record.business_id,
            table_id=record.table_id,
            table_name=table_name,
            location_id=location_id,
            status=record.status,
            opened_at=record.opened_at,
            closed_at=record.closed_at,
            items=[
                OrderItem(
                    id=item.id,
                    product_id=item.product_id,
                    product_name=name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    notes=item.notes,
                    is_composite=is_composite,
                )
                for item, name, is_composite in items
            ],
        )

    async def set_status(self, order_id: UUID, status: str, *, closed_by: UUID | None = None) -> None:
        values: dict = {"status": status}
        if status not in policy.ACTIVE:
            values.update(closed_by=closed_by, closed_at=func.now())
        await self.session.execute(update(OrderRecord).where(OrderRecord.id == order_id).values(**values))

    # ----------------------------------------------------------------- líneas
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
    ) -> UUID:
        record = OrderItemRecord(
            business_id=business_id,
            order_id=order_id,
            product_id=product_id,
            quantity=quantity,
            unit_price=unit_price,
            notes=notes,
            created_by=created_by,
        )
        self.session.add(record)
        await self.session.flush()
        return record.id

    async def update_item(self, order_id: UUID, item_id: UUID, changes: dict) -> None:
        await self.session.execute(
            update(OrderItemRecord)
            .where(OrderItemRecord.order_id == order_id, OrderItemRecord.id == item_id)
            .values(**changes)
        )

    async def delete_item(self, order_id: UUID, item_id: UUID) -> None:
        await self.session.execute(
            delete(OrderItemRecord).where(OrderItemRecord.order_id == order_id, OrderItemRecord.id == item_id)
        )
