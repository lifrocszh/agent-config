from shop.customers import Customer
from shop.promotions import Promo
from shop.shelf import shelf_prices


def test_shelf_price():
    assert shelf_prices(Customer("c1", "Ada"))["MUG"] == 1500


def test_shelf_price_with_promo():
    assert shelf_prices(Customer("c1", "Ada"), Promo(("MUG",), 10))["MUG"] == 1350
