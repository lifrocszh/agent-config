"""Nightly subscription renewals."""

from collections.abc import Iterable
from dataclasses import dataclass

from .customers import Customer
from .models import LineItem, Order
from .pricebook import prices_for
from .pricing import order_total
from .promotions import Promo, with_promo


@dataclass(frozen=True)
class Renewal:
    id: str
    customer: Customer
    basket: tuple[tuple[str, int], ...]
    promo: Promo | None = None


def renewal_order(renewal: Renewal) -> Order:
    prices = with_promo(prices_for(renewal.customer), renewal.promo)
    return Order(
        renewal.id,
        tuple(LineItem(sku, prices[sku]["cents"], n) for sku, n in renewal.basket),
    )


def run_renewals(renewals: Iterable[Renewal]) -> list[tuple[str, int]]:
    """Charge every renewal: (id, pre-tax cents) in the order they were processed."""
    return [(r.id, order_total(renewal_order(r))) for r in renewals]
