from shop.coupons import coupon_amount


def test_coupon_amount():
    assert coupon_amount(1000, 10) == 100
