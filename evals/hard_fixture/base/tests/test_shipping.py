from shop.models import LineItem, Order
from shop.shipping import shipping_cents


def test_free_from_fifty_euro():
    assert shipping_cents(Order("1", (LineItem("A", 5000, 1),))) == 0
    assert shipping_cents(Order("1", (LineItem("A", 4999, 1),))) == 495
