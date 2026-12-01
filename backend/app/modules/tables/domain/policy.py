"""Reglas de mesas y comandas. Lógica pura.

Estado de la mesa: se deriva de su comanda activa, nunca se guarda (como el estado de inventario).
  sin comanda activa -> AVAILABLE (disponible)
  comanda OPEN       -> OCCUPIED  (ocupada: se pueden agregar y modificar productos)
  comanda BILLING    -> BILLING   (por cobrar: cuenta pedida, la comanda queda congelada)

Ciclo de la comanda:
  OPEN --bill--> BILLING --reopen--> OPEN
  OPEN | BILLING --close--> CLOSED     (cada línea se convierte en una venta confirmada)
  OPEN | BILLING --cancel--> CANCELLED (no genera ventas ni toca el inventario)
"""
from collections.abc import Iterable
from decimal import Decimal
from uuid import UUID

OPEN, BILLING, CLOSED, CANCELLED = "OPEN", "BILLING", "CLOSED", "CANCELLED"
ACTIVE = (OPEN, BILLING)

AVAILABLE, OCCUPIED = "AVAILABLE", "OCCUPIED"
_TABLE_STATUS = {None: AVAILABLE, OPEN: OCCUPIED, BILLING: BILLING}

SALE_SOURCE = "MESA"  # sales.source de las ventas que genera el cierre

_ALLOWED = {
    "edit": {OPEN},
    "bill": {OPEN},
    "reopen": {BILLING},
    "close": {OPEN, BILLING},
    "cancel": {OPEN, BILLING},
}
_BLOCKED = {
    "edit": "La cuenta ya se pidió: reábrela para agregar o modificar productos",
    "bill": "La cuenta ya se había pedido",
    "reopen": "Solo se puede reabrir una cuenta pedida",
}
_FINISHED = {CLOSED: "La comanda ya se cerró", CANCELLED: "La comanda está cancelada"}


def table_status(order_status: str | None) -> str:
    return _TABLE_STATUS.get(order_status, AVAILABLE)


def transition_error(action: str, status: str) -> str | None:
    """Mensaje de por qué `action` no se puede hacer sobre una comanda en `status` (None = se puede)."""
    if status in _ALLOWED[action]:
        return None
    return _FINISHED.get(status) or _BLOCKED.get(action) or "Operación no permitida"


def order_total(lines: Iterable[tuple[int, Decimal]]) -> Decimal:
    """Total de (cantidad, precio unitario): mismo cálculo que sales.total_amount."""
    return sum((Decimal(price) * quantity for quantity, price in lines), Decimal(0))


def same_line(
    line_notes: str | None, line_price: Decimal, notes: str | None, unit_price: Decimal
) -> bool:
    """Agregar el mismo producto con igual precio y nota suma a la línea existente."""
    return (line_notes or None) == (notes or None) and Decimal(line_price) == Decimal(unit_price)


def stock_shortages(needed: dict[UUID, int], available: dict[UUID, int]) -> list[UUID]:
    """Productos cuya cantidad pedida supera el stock. Los compuestos no van aquí: los valida el trigger."""
    return [pid for pid, qty in needed.items() if qty > available.get(pid, 0)]


def units_by_product(lines: Iterable[tuple[UUID, int]]) -> dict[UUID, int]:
    totals: dict[UUID, int] = {}
    for product_id, quantity in lines:
        totals[product_id] = totals.get(product_id, 0) + quantity
    return totals
