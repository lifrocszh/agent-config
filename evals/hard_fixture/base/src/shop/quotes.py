"""Priced offers from the sales team. Accepting one creates an order."""

from dataclasses import dataclass
from datetime import date

from .models import LineItem, Order


@dataclass(frozen=True)
class QuoteLine:
    sku: str
    list_cents: int
    units: int


@dataclass(frozen=True)
class Quote:
    id: str
    lines: tuple[QuoteLine, ...]
    issued_on: date


def quote_total(quote: Quote) -> int:
    """Pre-tax total the customer signs for."""
    return sum(line.list_cents * line.units for line in quote.lines)


def accept(quote: Quote, order_id: str, coupon_pct: int = 0) -> Order:
    """The order a signed quote turns into. It is priced as of the day the quote was issued."""
    items = tuple(
        LineItem(line.sku, line.list_cents, line.units) for line in quote.lines
    )
    return Order(order_id, items, coupon_pct, placed_on=quote.issued_on)
