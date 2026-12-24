from . import price_service
from .customers import Customer
from .recent import RecentCache

_cache = RecentCache(
    lambda group, region: price_service.fetch_prices(group, region), size=4
)


def prices_for(customer: Customer) -> dict[str, dict[str, int]]:
    """Unit prices for this customer's group and region."""
    prices: dict[str, dict[str, int]] = _cache.get(customer.group, customer.region)
    return prices
