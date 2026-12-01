"""Fachada de aplicación de mesas y comandas: un commit por operación."""
from uuid import UUID

from app.modules.products.infrastructure.repository import SqlProductRepository
from app.modules.sales.infrastructure.repository import SqlSaleRepository
from app.modules.tables.application import handlers
from app.modules.tables.application.commands import (
    AddItemCommand,
    CloseOrderCommand,
    SaveTableCommand,
    UpdateItemCommand,
)
from app.modules.tables.infrastructure.repository import SqlTableRepository
from app.shared.api.dependencies import CurrentUser
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork


class TablesFacade:
    def __init__(self, uow: SqlAlchemyUnitOfWork) -> None:
        self.uow = uow
        self.tables = SqlTableRepository(uow.session)
        self.products = SqlProductRepository(uow.session)
        self.sales = SqlSaleRepository(uow.session)

    async def _commit(self, result):
        await self.uow.commit()
        return result

    async def list(self, actor: CurrentUser, location_id: UUID | None):
        return await handlers.list_tables(self.tables, actor, location_id)

    async def save_table(self, command: SaveTableCommand):
        return await self._commit(await handlers.save_table(self.tables, command))

    async def remove_table(self, actor: CurrentUser, table_id: UUID):
        return await self._commit(await handlers.remove_table(self.tables, actor, table_id))

    async def open_order(self, actor: CurrentUser, table_id: UUID):
        return await self._commit(await handlers.open_order(self.tables, actor, table_id))

    async def get_order(self, actor: CurrentUser, order_id: UUID):
        return await handlers.get_order(self.tables, actor, order_id)

    async def add_item(self, command: AddItemCommand):
        return await self._commit(await handlers.add_item(self.tables, self.products, command))

    async def update_item(self, command: UpdateItemCommand):
        return await self._commit(await handlers.update_item(self.tables, self.products, command))

    async def remove_item(self, actor: CurrentUser, order_id: UUID, item_id: UUID):
        return await self._commit(await handlers.remove_item(self.tables, actor, order_id, item_id))

    async def request_bill(self, actor: CurrentUser, order_id: UUID):
        return await self._commit(await handlers.request_bill(self.tables, actor, order_id))

    async def reopen(self, actor: CurrentUser, order_id: UUID):
        return await self._commit(await handlers.reopen(self.tables, actor, order_id))

    async def cancel(self, actor: CurrentUser, order_id: UUID):
        return await self._commit(await handlers.cancel(self.tables, actor, order_id))

    async def close(self, command: CloseOrderCommand):
        return await self._commit(await handlers.close_order(self.tables, self.products, self.sales, command))
