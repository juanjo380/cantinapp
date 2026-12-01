"""Handlers de mesas y comandas.

El cierre convierte cada línea de la comanda en una fila de `sales` (source = 'MESA') con el
mismo repositorio que las ventas manuales: el trigger `trg_sales_inventory` descuenta el stock
(o los componentes de un compuesto) y los análisis, predicciones y alertas las ven como
cualquier otra venta.
"""
from uuid import UUID

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnprocessableError,
)
from app.modules.products.domain.entities import Product
from app.modules.products.domain.repository import ProductRepository
from app.modules.sales.domain.repository import SaleRepository
from app.modules.tables.application.commands import (
    AddItemCommand,
    CloseOrderCommand,
    SaveTableCommand,
    UpdateItemCommand,
)
from app.modules.tables.domain import policy
from app.modules.tables.domain.entities import DiningTable, Order, TableView
from app.modules.tables.domain.repository import TableRepository
from app.shared.api.dependencies import CurrentUser


# ---------------------------------------------------------------------- mesas
async def list_tables(repo: TableRepository, actor: CurrentUser, location_id: UUID | None) -> list[TableView]:
    return await repo.list_tables(actor.business_id, location_id=actor.scoped_location(location_id))


async def save_table(repo: TableRepository, command: SaveTableCommand) -> DiningTable:
    actor = command.actor
    _require_admin(actor)
    if command.table_id:
        await _visible_table(repo, actor, command.table_id)
    # Quien tiene sede asignada solo crea mesas en su sede.
    location_id = actor.location_id or command.location_id
    name = command.name.strip()
    if await repo.name_taken(actor.business_id, location_id, name, exclude=command.table_id):
        raise ConflictError(f"Ya existe una mesa llamada «{name}» en esta sede")
    return await repo.save_table(
        actor.business_id,
        command.table_id,
        {"name": name, "seats": command.seats, "location_id": location_id},
    )


async def remove_table(repo: TableRepository, actor: CurrentUser, table_id: UUID) -> None:
    _require_admin(actor)
    await _visible_table(repo, actor, table_id)
    if await repo.active_order_id(actor.business_id, table_id):
        raise ConflictError("La mesa tiene una cuenta abierta: ciérrala o cancélala antes de eliminarla")
    await repo.deactivate_table(actor.business_id, table_id)


# ------------------------------------------------------------------- comandas
async def open_order(repo: TableRepository, actor: CurrentUser, table_id: UUID) -> Order:
    await _visible_table(repo, actor, table_id)
    if await repo.active_order_id(actor.business_id, table_id):
        raise ConflictError("La mesa ya tiene una cuenta abierta")
    order_id = await repo.open_order(actor.business_id, table_id, actor.user_id)
    if order_id is None:  # otro mesero la abrió al mismo tiempo
        raise ConflictError("La mesa ya tiene una cuenta abierta")
    return await repo.get_order(actor.business_id, order_id)


async def get_order(repo: TableRepository, actor: CurrentUser, order_id: UUID) -> Order:
    return await _visible_order(repo, actor, order_id)


async def add_item(repo: TableRepository, products: ProductRepository, command: AddItemCommand) -> Order:
    actor = command.actor
    order = await _editable_order(repo, actor, command.order_id)
    product = await products.get(actor.business_id, command.product_id)
    if product is None or not product.is_active:
        raise NotFoundError("Producto no encontrado")

    unit_price = command.unit_price if command.unit_price is not None else product.price
    notes = (command.notes or "").strip() or None
    in_order = sum(i.quantity for i in order.items if i.product_id == product.id)
    await _check_stock(products, product, in_order + command.quantity)

    line = next(
        (
            i
            for i in order.items
            if i.product_id == product.id and policy.same_line(i.notes, i.unit_price, notes, unit_price)
        ),
        None,
    )
    if line:
        await repo.update_item(order.id, line.id, {"quantity": line.quantity + command.quantity})
    else:
        await repo.add_item(
            business_id=actor.business_id,
            order_id=order.id,
            product_id=product.id,
            quantity=command.quantity,
            unit_price=unit_price,
            notes=notes,
            created_by=actor.user_id,
        )
    return await repo.get_order(actor.business_id, order.id)


async def update_item(repo: TableRepository, products: ProductRepository, command: UpdateItemCommand) -> Order:
    actor = command.actor
    order = await _editable_order(repo, actor, command.order_id)
    line = next((i for i in order.items if i.id == command.item_id), None)
    if line is None:
        raise NotFoundError("Ese producto ya no está en la comanda")

    changes = {}
    if command.changes.get("quantity") is not None:
        quantity = command.changes["quantity"]
        product = await products.get(actor.business_id, line.product_id)
        others = sum(i.quantity for i in order.items if i.product_id == line.product_id and i.id != line.id)
        if quantity > line.quantity:  # bajar la cantidad siempre se puede
            await _check_stock(products, product, others + quantity)
        changes["quantity"] = quantity
    if "notes" in command.changes:
        changes["notes"] = (command.changes["notes"] or "").strip() or None
    if changes:
        await repo.update_item(order.id, line.id, changes)
    return await repo.get_order(actor.business_id, order.id)


async def remove_item(repo: TableRepository, actor: CurrentUser, order_id: UUID, item_id: UUID) -> Order:
    order = await _editable_order(repo, actor, order_id)
    if not any(i.id == item_id for i in order.items):
        raise NotFoundError("Ese producto ya no está en la comanda")
    await repo.delete_item(order.id, item_id)
    return await repo.get_order(actor.business_id, order.id)


async def request_bill(repo: TableRepository, actor: CurrentUser, order_id: UUID) -> Order:
    order = await _order_for(repo, actor, order_id, "bill")
    if not order.items:
        raise UnprocessableError("Agrega productos antes de pedir la cuenta")
    await repo.set_status(order.id, policy.BILLING)
    return await repo.get_order(actor.business_id, order.id)


async def reopen(repo: TableRepository, actor: CurrentUser, order_id: UUID) -> Order:
    order = await _order_for(repo, actor, order_id, "reopen")
    await repo.set_status(order.id, policy.OPEN)
    return await repo.get_order(actor.business_id, order.id)


async def cancel(repo: TableRepository, actor: CurrentUser, order_id: UUID) -> Order:
    order = await _order_for(repo, actor, order_id, "cancel")
    if order.items and not actor.is_admin:
        raise ForbiddenError("Solo el dueño o un administrador puede cancelar una cuenta con productos")
    await repo.set_status(order.id, policy.CANCELLED, closed_by=actor.user_id)
    return await repo.get_order(actor.business_id, order.id)


async def close_order(
    repo: TableRepository, products: ProductRepository, sales: SaleRepository, command: CloseOrderCommand
) -> Order:
    actor = command.actor
    order = await _order_for(repo, actor, command.order_id, "close")
    if not order.items:
        raise UnprocessableError("La comanda no tiene productos: cancélala en vez de cerrarla")

    # Validación previa con mensaje claro (como register_sale). Los compuestos los valida el trigger
    # componente por componente: si falta stock, la BD responde check_violation -> 422 y nada se guarda.
    composites_on = await products.composites_enabled(actor.business_id)
    catalog: dict[UUID, Product] = {}
    for item in order.items:
        if item.product_id not in catalog:
            catalog[item.product_id] = await products.get(actor.business_id, item.product_id)
    inactive = [p.name for p in catalog.values() if not p.is_active]
    if inactive:
        raise UnprocessableError(f"Ya no están activos: {', '.join(inactive)}. Quítalos de la comanda para cerrarla")
    simple = [(i.product_id, i.quantity) for i in order.items if not (catalog[i.product_id].is_composite and composites_on)]
    needed = policy.units_by_product(simple)
    short = policy.stock_shortages(needed, {pid: catalog[pid].stock_quantity for pid in needed})
    if short:
        detail = ", ".join(f"{catalog[p].name} (pedido {needed[p]}, disponible {catalog[p].stock_quantity})" for p in short)
        raise UnprocessableError(f"Stock insuficiente para cerrar la cuenta: {detail}")

    for item in order.items:
        await sales.add(
            business_id=actor.business_id,
            product_id=item.product_id,
            sale_date=command.sale_date,
            quantity=item.quantity,
            unit_price=item.unit_price,
            source=policy.SALE_SOURCE,
            affects_inventory=True,
            created_by=actor.user_id,
            location_id=order.location_id,
            order_id=order.id,
        )
    await repo.set_status(order.id, policy.CLOSED, closed_by=actor.user_id)

    closed = await repo.get_order(actor.business_id, order.id)
    closed.sale_date = command.sale_date
    closed.sales_count = len(order.items)
    return closed


# ------------------------------------------------------------------- apoyo
def _require_admin(actor: CurrentUser) -> None:
    if not actor.is_admin:
        raise ForbiddenError("Solo el dueño o un administrador puede configurar las mesas")


def _in_scope(actor: CurrentUser, location_id: UUID | None) -> bool:
    """Quien tiene sede asignada solo ve las mesas de su sede (como en ventas)."""
    return actor.location_id is None or actor.location_id == location_id


async def _visible_table(repo: TableRepository, actor: CurrentUser, table_id: UUID) -> DiningTable:
    table = await repo.get_table(actor.business_id, table_id)
    if table is None or not _in_scope(actor, table.location_id):
        raise NotFoundError("Mesa no encontrada")
    return table


async def _visible_order(repo: TableRepository, actor: CurrentUser, order_id: UUID, *, lock: bool = False) -> Order:
    order = await repo.get_order(actor.business_id, order_id, lock=lock)
    if order is None or not _in_scope(actor, order.location_id):
        raise NotFoundError("Comanda no encontrada")
    return order


async def _order_for(repo: TableRepository, actor: CurrentUser, order_id: UUID, action: str) -> Order:
    """Comanda bloqueada hasta el commit y en un estado que permite `action` (si no, 409)."""
    order = await _visible_order(repo, actor, order_id, lock=True)
    error = policy.transition_error(action, order.status)
    if error:
        raise ConflictError(error)
    return order


async def _editable_order(repo: TableRepository, actor: CurrentUser, order_id: UUID) -> Order:
    return await _order_for(repo, actor, order_id, "edit")


async def _check_stock(products: ProductRepository, product: Product, quantity: int) -> None:
    # Un compuesto no tiene stock propio: el trigger valida sus componentes al cerrar.
    if product.is_composite and await products.composites_enabled(product.business_id):
        return
    if quantity > product.stock_quantity:
        raise UnprocessableError(f"Stock insuficiente de {product.name}: disponible {product.stock_quantity}")
