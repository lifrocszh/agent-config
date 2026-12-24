from shop.ids import order_id


def test_order_id():
    assert order_id(48210) == "SO-00048210"


def test_ids_sort_as_text():
    assert sorted([order_id(100000), order_id(99999)]) == [
        order_id(99999),
        order_id(100000),
    ]
