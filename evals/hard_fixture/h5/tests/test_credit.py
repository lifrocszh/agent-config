from datetime import date

from shop.credit import credit_used
from shop.models import LineItem, Order
from shop.pricing import line_total, order_total
from shop.store import to_record

TEA = LineItem("TEA", 1000, 3)


def test_total_with_credit():
    o = Order("1", (TEA,), credit_cents=500)
    assert order_total(o) == line_total(TEA) - credit_used(o, line_total(TEA))


def test_only_the_needed_credit_is_used():
    assert credit_used(Order("1", (TEA,), credit_cents=9000), 3000) == 3000


def test_expired_credit():
    o = Order(
        "1",
        (TEA,),
        credit_cents=500,
        placed_on=date(2026, 5, 2),
        credit_until=date(2026, 5, 1),
    )
    assert order_total(o) == 3000


def test_credit_is_saved():
    o = Order("1", (TEA,), credit_cents=500, credit_until=date(2026, 5, 1))
    assert to_record(o)["credit_until"] == "2026-05-01"
