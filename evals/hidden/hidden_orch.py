"""Held-out acceptance tests for the three orchestrated tickets."""
from shop.models import LineItem, Order
from shop.pricing import order_total
from shop.shipping import shipping_cents
from shop.tax import add_tax


def o(*items, coupon=0):
    return Order("t", tuple(items), coupon)


def test_volume_discount():
    assert order_total(o(LineItem("A", 67, 15))) == 904
    assert order_total(o(LineItem("A", 100, 9))) == 900


def test_samples_are_free():
    assert order_total(o(LineItem("SAMPLE-1", 500, 2), LineItem("A", 100, 1))) == 100


def test_discount_and_samples_together():
    assert order_total(o(LineItem("SAMPLE-1", 500, 20), LineItem("A", 100, 10))) == 900


def test_shipping():
    assert shipping_cents(o(LineItem("A", 4999, 1))) == 495
    assert shipping_cents(o(LineItem("A", 5000, 1))) == 0


def test_tax_rounding_unchanged():
    assert add_tax(333) == 400
