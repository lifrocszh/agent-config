from datetime import date

from shop.pricing import order_total
from shop.quotes import Quote, QuoteLine, accept, quote_total


def test_accept_keeps_the_price():
    q = Quote("Q1", (QuoteLine("A", 250, 4),), date(2026, 1, 5))
    assert quote_total(q) == 1000
    assert order_total(accept(q, "SO-1")) == 1000
