"""Endpoints de mesas y comandas (atención presencial).

Mesas:    GET/POST /api/tables, PUT/DELETE /api/tables/{id}, POST /api/tables/{id}/orders (abrir cuenta)
Comandas: GET /api/orders/{id}, líneas en /api/orders/{id}/items, y las transiciones
          /bill (pedir cuenta), /reopen, /close (venta confirmada) y /cancel.
"""
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends

from app.modules.tables.api.schemas import (
    CloseIn,
    ItemIn,
    ItemUpdate,
    OrderOut,
    TableIn,
    TableOut,
)
from app.modules.tables.application.commands import (
    AddItemCommand,
    CloseOrderCommand,
    SaveTableCommand,
    UpdateItemCommand,
)
from app.modules.tables.application.facade import TablesFacade
from app.shared.api.dependencies import CurrentUser, get_current_user
from app.shared.infrastructure.unit_of_work import SqlAlchemyUnitOfWork, get_uow

router = APIRouter(prefix="/api", tags=["tables"])


# ---------------------------------------------------------------------- mesas
@router.get("/tables", response_model=list[TableOut])
async def list_tables(
    location_id: UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return [TableOut(**t.__dict__) for t in await TablesFacade(uow).list(user, location_id)]


@router.post("/tables", response_model=TableOut, status_code=201)
async def create_table(
    body: TableIn,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    table = await TablesFacade(uow).save_table(SaveTableCommand(actor=user, **body.model_dump()))
    return TableOut(**table.__dict__)


@router.put("/tables/{table_id}", response_model=TableOut)
async def update_table(
    table_id: UUID,
    body: TableIn,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    table = await TablesFacade(uow).save_table(SaveTableCommand(actor=user, table_id=table_id, **body.model_dump()))
    return TableOut(**table.__dict__)


@router.delete("/tables/{table_id}", status_code=204)
async def delete_table(
    table_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    await TablesFacade(uow).remove_table(user, table_id)


@router.post("/tables/{table_id}/orders", response_model=OrderOut, status_code=201)
async def open_order(
    table_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return OrderOut.of(await TablesFacade(uow).open_order(user, table_id))


# ------------------------------------------------------------------- comandas
@router.get("/orders/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return OrderOut.of(await TablesFacade(uow).get_order(user, order_id))


@router.post("/orders/{order_id}/items", response_model=OrderOut, status_code=201)
async def add_item(
    order_id: UUID,
    body: ItemIn,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    order = await TablesFacade(uow).add_item(AddItemCommand(actor=user, order_id=order_id, **body.model_dump()))
    return OrderOut.of(order)


@router.patch("/orders/{order_id}/items/{item_id}", response_model=OrderOut)
async def update_item(
    order_id: UUID,
    item_id: UUID,
    body: ItemUpdate,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    order = await TablesFacade(uow).update_item(
        UpdateItemCommand(actor=user, order_id=order_id, item_id=item_id, changes=body.model_dump(exclude_unset=True))
    )
    return OrderOut.of(order)


@router.delete("/orders/{order_id}/items/{item_id}", response_model=OrderOut)
async def remove_item(
    order_id: UUID,
    item_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return OrderOut.of(await TablesFacade(uow).remove_item(user, order_id, item_id))


@router.post("/orders/{order_id}/bill", response_model=OrderOut)
async def request_bill(
    order_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return OrderOut.of(await TablesFacade(uow).request_bill(user, order_id))


@router.post("/orders/{order_id}/reopen", response_model=OrderOut)
async def reopen_order(
    order_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return OrderOut.of(await TablesFacade(uow).reopen(user, order_id))


@router.post("/orders/{order_id}/close", response_model=OrderOut)
async def close_order(
    order_id: UUID,
    body: CloseIn | None = None,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    """Cierra la cuenta: cada línea se registra como venta (source MESA) y descuenta inventario."""
    order = await TablesFacade(uow).close(
        CloseOrderCommand(actor=user, order_id=order_id, sale_date=(body and body.sale_date) or date.today())
    )
    return OrderOut.of(order)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(
    order_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    uow: SqlAlchemyUnitOfWork = Depends(get_uow),
):
    return OrderOut.of(await TablesFacade(uow).cancel(user, order_id))
