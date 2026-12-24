import pytest

from shop.models import LineItem, Order
from shop.refunds import refund_amount


def test_refund_with_coupon():
    o = Order("1", (LineItem("A", 100, 5),), coupon_pct=10)
    assert refund_amount(o, "A", 2) <= 200


def test_cannot_refund_more_than_bought():
    with pytest.raises(ValueError):
        refund_amount(Order("1", (LineItem("A", 100, 1),)), "A", 2)
