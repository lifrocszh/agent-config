from shop import price_service
from shop.customers import Customer
from shop.promotions import Promo
from shop.renewals import Renewal, run_renewals

ADA = Customer("c1", "Ada", "trade", "east")


def test_plain_renewal():
    assert run_renewals([Renewal("r1", ADA, (("TEA", 2),))]) == [("r1", 2240)]


def test_promo_renewal():
    assert run_renewals([Renewal("r1", ADA, (("TEA", 2),), Promo(("TEA",), 25))]) == [
        ("r1", 1680)
    ]


def test_prices_are_remembered():
    before = price_service.requests_sent()
    run_renewals([Renewal(f"r{i}", ADA, (("MUG", 1),)) for i in range(20)])
    assert price_service.requests_sent() == before + 1
