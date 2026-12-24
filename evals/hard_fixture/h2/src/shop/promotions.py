from dataclasses import dataclass

from .money import pct_of


@dataclass(frozen=True)
class Promo:
    skus: tuple[str, ...]
    pct: int


def with_promo(
    prices: dict[str, dict[str, int]], promo: Promo | None
) -> dict[str, dict[str, int]]:
    """Prices after the promotion."""
    if promo is not None:
        for sku in promo.skus:
            prices[sku]["cents"] -= pct_of(prices[sku]["cents"], promo.pct)
    return prices
