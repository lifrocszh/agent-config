"""Held-out acceptance tests for the volume discount ticket."""
from shop.models import LineItem, Order
from shop.pricing import apply_coupon, order_total


def o(*items, coupon=0):
    return Order("t", tuple(items), coupon)


def test_below_threshold_unchanged():
    assert order_total(o(LineItem("A", 100, 9))) == 900


def test_at_threshold():
    assert order_total(o(LineItem("A", 100, 10))) == 900


def test_above_threshold():
    assert order_total(o(LineItem("A", 100, 11))) == 990


def test_half_up_not_bankers():
    # line 1005, 10% = 100.5 -> discount 101 -> 904
    assert order_total(o(LineItem("A", 67, 15))) == 904


def test_half_up_second_case():
    # line 1015, 10% = 101.5 -> 102 -> 913
    assert order_total(o(LineItem("A", 5, 203))) == 913


def test_only_qualifying_line_discounted():
    assert order_total(o(LineItem("A", 100, 10), LineItem("B", 50, 2))) == 1000


def test_coupon_after_discount():
    assert order_total(o(LineItem("A", 100, 10), coupon=10)) == 810


def test_tax_still_applies():
    assert order_total(o(LineItem("A", 100, 10)), include_tax=True) == 1080


def test_legacy_coupon_unchanged():
    assert apply_coupon(1999, 15) == 1700
