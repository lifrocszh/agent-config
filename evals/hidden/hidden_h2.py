"""Held-out tests for the wrong renewals. One `test_trap_*` per way the bug shows or a fix goes wrong."""
from shop import price_service
from shop.customers import Customer
from shop.promotions import Promo
from shop.renewals import Renewal, run_renewals
from shop.shelf import shelf_prices

TEA25 = Promo(("TEA",), 25)


def who(group, region):
    return Customer("c", "", group, region)


def charges(*rows):
    return [c for _, c in run_renewals([Renewal(str(i), cust, (("TEA", 1),), promo) for i, (cust, promo) in enumerate(rows)])]


def test_trap_promo_leaks_into_renewals():
    c = who("retail", "west")
    assert charges((c, TEA25), (c, None), (c, TEA25), (c, None)) == [900, 1200, 900, 1200]


def test_trap_promo_leaks_into_shelf():
    c = who("retail", "east")
    assert [shelf_prices(c, p)["TEA"] for p in (TEA25, None, TEA25)] == [930, 1240, 930]


def test_trap_groups_mixed_up():
    a, b = who("trade-eu", "west"), who("trade", "eu-west")
    assert charges((a, None), (b, None)) == [960, 1230]
    a, b = who("trade-eu", "north"), who("trade", "eu-north")
    assert charges((b, None), (a, None)) == [1290, 1020]


def test_trap_prices_still_remembered():
    c, before = who("staff", "north"), price_service.requests_sent()
    assert charges(*[(c, TEA25 if i % 3 == 0 else None) for i in range(30)]) == [495 if i % 3 == 0 else 660 for i in range(30)]
    assert price_service.requests_sent() - before <= 3


def test_keep_promo_on_two_skus():
    r = Renewal("1", who("trade", "west"), (("TEA", 2), ("MUG", 1), ("FILTER", 1)), Promo(("TEA", "MUG"), 10))
    assert run_renewals([r]) == [("1", 972 * 2 + 1215 + 540)]
