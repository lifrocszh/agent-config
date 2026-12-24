from shop.invoice import invoice_lines
from shop.models import LineItem, Order
from shop.pricing import order_total
from shop.shipping import FREE_SHIPPING_CENTS, free_shipping
from shop.store import dumps, loads
from shop.wrapping import wrapping_fee


def wrapped(qty, cents=100):
    return Order("SO-1", (LineItem("MUG", cents, qty, wrapped=True),))


def test_fee_per_unit():
    assert wrapping_fee(wrapped(2)) == 500


def test_fee_maximum():
    assert wrapping_fee(wrapped(6)) == 1000


def test_fee_in_total():
    assert order_total(wrapped(2)) == 700
    assert invoice_lines(wrapped(2)) == [("MUG", 200), ("wrapping", 500)]


def test_free_shipping():
    o = wrapped(2, 2300)
    assert free_shipping(o) == (order_total(o) >= FREE_SHIPPING_CENTS)


def test_saved():
    assert loads(dumps(wrapped(2))) == wrapped(2)
