from shop.models import LineItem, Order
from shop.shipping import shipping_cents


def test_free_shipping_limit():
    assert shipping_cents(Order("1", (LineItem("A", 4000, 1),))) == 0
    assert shipping_cents(Order("1", (LineItem("A", 3999, 1),))) == 495
