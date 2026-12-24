from shop.coupons import coupon_amount
from shop.models import LineItem, Order


def test_coupon_amount():
    assert coupon_amount(Order("1", (LineItem("A", 500, 2),), coupon_pct=10)) == 100


def test_coupon_skips_gift_cards():
    o = Order("1", (LineItem("A", 500, 2), LineItem("GIFT-50", 5000, 1)), coupon_pct=10)
    assert coupon_amount(o) == 100
