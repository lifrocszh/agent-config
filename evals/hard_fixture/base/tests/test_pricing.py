from shop.models import LineItem, Order
from shop.pricing import line_total, order_total


def test_line_total():
    assert line_total(LineItem("A", 250, 4)) == 1000


def test_order_total_plain():
    o = Order("1", (LineItem("A", 100, 2), LineItem("B", 50, 1)))
    assert order_total(o, include_tax=False) == 250


def test_order_total_with_tax():
    o = Order("1", (LineItem("A", 100, 2),))
    assert order_total(o, include_tax=True) == 240


def test_coupon():
    assert order_total(Order("1", (LineItem("A", 1999, 1),), coupon_pct=15)) == 1699
