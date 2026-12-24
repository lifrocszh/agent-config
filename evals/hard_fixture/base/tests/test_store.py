from shop.models import LineItem, Order
from shop.store import dumps, loads


def test_round_trip():
    o = Order("SO-1", (LineItem("A", 100, 2),), coupon_pct=5)
    assert loads(dumps(o)) == o
