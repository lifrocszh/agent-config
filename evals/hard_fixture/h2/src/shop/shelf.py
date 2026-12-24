"""Prices shown on the product pages."""

from .customers import Customer
from .pricebook import prices_for
from .promotions import Promo, with_promo


def shelf_prices(customer: Customer, promo: Promo | None = None) -> dict[str, int]:
    return {
        sku: p["cents"] for sku, p in with_promo(prices_for(customer), promo).items()
    }
