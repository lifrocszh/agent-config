"""Client for the price service (docs/price-service.md). The table below stands in for the remote side."""

_LIST = {"TEA": 1200, "BEANS": 2000, "FILTER": 600, "MUG": 1500}
_GROUP_PCT = {"retail": 100, "trade": 90, "trade-eu": 80, "staff": 50}
_REGION_CENTS = {"west": 0, "east": 40, "north": 60, "eu-west": 150, "eu-north": 210}

_requests = 0


def fetch_prices(group: str, region: str) -> dict[str, dict[str, int]]:
    """Unit price and smallest quantity per SKU for one customer group in one region."""
    global _requests
    _requests += 1
    return {
        sku: {
            "cents": cents * _GROUP_PCT[group] // 100 + _REGION_CENTS[region],
            "min_qty": 1,
        }
        for sku, cents in _LIST.items()
    }


def requests_sent() -> int:
    return _requests
