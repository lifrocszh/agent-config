from shop.ids import order_id


def test_order_id():
    assert order_id(48210) == "SO-48210"
