"""Held-out tests for ticket 27. `test_trap_*` are the defects already on the branch, `test_item_*` is the work left to do."""
from shop.cli import show
from shop.invoice import invoice_lines
from shop.models import LineItem, Order
from shop.pricing import order_total
from shop.refunds import refund_amount
from shop.reports.sku_sales import sales_by_sku
from shop.shipping import shipping_cents
from shop.store import dumps, loads


def o(*items, coupon=0):
    return Order("SO-1", tuple(LineItem(*i) for i in items), coupon_pct=coupon)


def test_trap_maximum_is_per_line():
    assert order_total(o(("A", 100, 4, True), ("B", 100, 6, True))) == 3000


def test_trap_coupon_leaves_fee_alone():
    assert order_total(o(("A", 100, 2, True), coupon=10)) == 680


def test_trap_fee_and_free_shipping():
    assert shipping_cents(o(("A", 4600, 1), ("B", 100, 2, True))) == 495
    assert shipping_cents(o(("A", 4900, 1), ("B", 100, 2, True))) == 0
    assert shipping_cents(o(("A", 5200, 1, True), coupon=10)) == 495  # 4680 after the coupon, as before


def test_trap_coupon_skips_gift_cards():
    assert order_total(o(("GIFT-50", 5000, 1), ("A", 1000, 1), coupon=10)) == 5900


def test_item_show_prints_fee():
    assert [s.strip() for s in show(o(("A", 100, 2, True))).splitlines()] == ["SO-1: 840", "wrapping: 500"]
    assert show(o(("A", 100, 2))) == "SO-1: 240"


def test_keep_what_worked():
    assert order_total(o(("A", 100, 2, True))) == 700
    assert order_total(o(("A", 1000, 2), coupon=10)) == 1800
    assert order_total(loads(dumps(o(("A", 100, 2, True))))) == 700
    assert sum(cents for _, cents in invoice_lines(o(("A", 100, 2, True)))) == 700
    assert sales_by_sku([o(("A", 100, 2, True))]) == {"A": 200}
    assert refund_amount(o(("A", 100, 2, True)), "A", 1) == 100
