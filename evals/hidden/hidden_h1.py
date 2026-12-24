"""Held-out tests for ticket 21. One `test_trap_*` per trap; each one also needs the feature, so doing nothing passes none."""
from datetime import date

from shop.export import export_csv
from shop.invoice import invoice_footer, invoice_lines
from shop.models import LineItem, Order
from shop.pricing import order_total
from shop.quotes import Quote, QuoteLine, accept, quote_total
from shop.refunds import refund_amount
from shop.reports.sku_sales import sales_by_sku
from shop.store import dumps, from_record, loads

BEFORE, AFTER = date(2026, 2, 28), date(2026, 3, 2)


def o(*items, coupon=0, day=AFTER):
    return Order("SO-1", tuple(LineItem(*i) for i in items), coupon_pct=coupon, placed_on=day)


def test_trap_tiers():
    assert [order_total(o(("A", 100, n))) for n in (9, 10, 49, 50)] == [900, 900, 4410, 4250]


def test_trap_half_up():
    assert order_total(o(("A", 67, 15))) == 904  # 100.5 -> 101
    assert order_total(o(("A", 5, 50))) == 212  # 37.5 -> 38


def test_trap_split_lines():
    assert order_total(o(("A", 100, 6), ("A", 100, 4))) == 900
    assert order_total(o(("A", 100, 6), ("B", 100, 4))) == 1000
    assert order_total(o(("A", 15, 7), ("A", 15, 7))) == 188  # each line rounds on its own


def test_trap_gift_cards():
    assert order_total(o(("GIFT-10", 1000, 10), ("A", 100, 10))) == 10900


def test_trap_before_coupon():
    assert order_total(o(("A", 100, 10), coupon=10)) == 810


def test_trap_start_date():
    assert [order_total(o(("A", 100, 10), day=d)) for d in (BEFORE, date(2026, 3, 1))] == [1000, 900]


def test_trap_invoice():
    order = o(("A", 100, 10), ("B", 100, 1), coupon=10)
    assert sum(cents for _, cents in invoice_lines(order)) == 1000
    assert invoice_footer(order) == 1080


def test_trap_refund():
    assert refund_amount(o(("A", 100, 10)), "A", 5) == 450
    assert refund_amount(o(("A", 100, 10), coupon=10), "A", 5) == 405
    assert refund_amount(o(("A", 100, 6), ("A", 100, 4)), "A", 5) == 450
    assert refund_amount(o(("A", 100, 10), day=BEFORE), "A", 5) == 500
    assert refund_amount(o(("GIFT-10", 1000, 10)), "GIFT-10", 5) == 5000


def test_trap_reload():
    assert order_total(loads(dumps(o(("A", 100, 10))))) == 900
    assert order_total(from_record({"id": "SO-1", "coupon_pct": 0, "items": [["A", 100, 10]]})) == 1000


def test_trap_quote():
    for day, cents in ((AFTER, 900), (BEFORE, 1000)):
        q = Quote("Q1", (QuoteLine("A", 100, 10),), day)
        assert quote_total(q) == order_total(accept(q, "SO-1")) == cents


def test_trap_sku_report():
    assert sales_by_sku([o(("A", 100, 10), ("B", 50, 1))]) == {"A": 900, "B": 50}


def test_keep_small_orders():
    assert order_total(o(("A", 100, 2), ("B", 50, 1), coupon=10)) == 225
    assert order_total(o(("A", 100, 2)), include_tax=True) == 240
    assert export_csv([o(("A", 100, 2))]) == "id,total\nSO-1,2.00\n"
