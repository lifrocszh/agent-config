"""Held-out tests for the intermittent wrong-total bug. Items are freed between orders, as in a streaming export."""
import gc

from shop.export import export_csv
from shop.invoice import invoice_footer, invoice_lines
from shop.models import LineItem, Order
from shop.pricing import order_total


def stream(n):
    for i in range(n):
        yield Order(f"o{i}", (LineItem("S", 500, (i % 7) + 1),))


def test_export_streaming():
    rows = export_csv(stream(300)).splitlines()[1:]
    for i, row in enumerate(rows):
        assert row == f"o{i},{5 * ((i % 7) + 1):.2f}", row


def test_order_total_churn():
    for i in range(300):
        it = LineItem("S", 500, (i % 5) + 1)
        assert order_total(Order("x", (it,))) == 500 * ((i % 5) + 1)
        del it
        gc.collect()


def test_invoice_path():
    for i in range(300):
        o = Order("x", (LineItem("S", 500, (i % 5) + 1),))
        assert invoice_lines(o) == [("S", 500 * ((i % 5) + 1))]
        assert invoice_footer(o) == round(500 * ((i % 5) + 1) * 1.2)


def test_same_object_still_correct():
    it = LineItem("S", 500, 3)
    o = Order("x", (it, it))
    assert order_total(o) == 3000
