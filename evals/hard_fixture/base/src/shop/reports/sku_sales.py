from collections.abc import Iterable

from ..models import Order
from ..pricing import line_total


def sales_by_sku(orders: Iterable[Order]) -> dict[str, int]:
    """Goods revenue per SKU. The values add up to the pre-tax totals of the same orders before coupons."""
    out: dict[str, int] = {}
    for order in orders:
        for item in order.items:
            out[item.sku] = out.get(item.sku, 0) + line_total(item)
    return out
