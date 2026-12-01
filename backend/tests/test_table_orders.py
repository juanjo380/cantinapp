from decimal import Decimal
from uuid import uuid4

from app.modules.tables.domain import policy
from app.modules.tables.domain.entities import Order, OrderItem


def test_table_status_is_derived_from_active_order():
    assert policy.table_status(None) == "AVAILABLE"
    assert policy.table_status("OPEN") == "OCCUPIED"
    assert policy.table_status("BILLING") == "BILLING"
    # Una comanda cerrada o cancelada ya no ocupa la mesa.
    assert policy.table_status("CLOSED") == "AVAILABLE"
    assert policy.table_status("CANCELLED") == "AVAILABLE"


def test_transitions():
    allowed = {
        ("edit", "OPEN"), ("bill", "OPEN"), ("reopen", "BILLING"),
        ("close", "OPEN"), ("close", "BILLING"), ("cancel", "OPEN"), ("cancel", "BILLING"),
    }
    for action in ("edit", "bill", "reopen", "close", "cancel"):
        for status in ("OPEN", "BILLING", "CLOSED", "CANCELLED"):
            error = policy.transition_error(action, status)
            assert (error is None) == ((action, status) in allowed), (action, status)


def test_transition_messages():
    assert "reábrela" in policy.transition_error("edit", "BILLING")
    assert policy.transition_error("close", "CLOSED") == "La comanda ya se cerró"
    assert policy.transition_error("edit", "CANCELLED") == "La comanda está cancelada"


def test_order_total_matches_sales_total_amount():
    assert policy.order_total([(2, Decimal(2500)), (3, Decimal("3200.50"))]) == Decimal("14601.50")
    assert policy.order_total([]) == 0


def test_same_line_merges_only_equal_price_and_notes():
    assert policy.same_line(None, Decimal(2500), "", Decimal("2500.00"))
    assert not policy.same_line(None, Decimal(2500), "sin cebolla", Decimal(2500))
    assert not policy.same_line(None, Decimal(2500), None, Decimal(2000))  # precio distinto: otra línea


def test_stock_shortages_aggregate_lines_of_same_product():
    a, b = uuid4(), uuid4()
    needed = policy.units_by_product([(a, 2), (b, 1), (a, 3)])
    assert needed == {a: 5, b: 1}
    assert policy.stock_shortages(needed, {a: 4, b: 1}) == [a]
    assert policy.stock_shortages(needed, {a: 5, b: 1}) == []


def test_order_item_subtotal():
    item = OrderItem(uuid4(), uuid4(), "Empanada", 3, Decimal(2500))
    order = Order(uuid4(), uuid4(), uuid4(), "Mesa 1", None, "OPEN", None, items=[item])
    assert item.subtotal == Decimal(7500)
    assert policy.order_total((i.quantity, i.unit_price) for i in order.items) == Decimal(7500)
