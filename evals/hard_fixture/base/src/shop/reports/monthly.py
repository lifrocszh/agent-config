from collections.abc import Iterable

from ..models import Order
from ..pricing import order_total


def monthly_totals(orders: Iterable[Order]) -> dict[str, int]:
    """Pre-tax revenue per calendar month, keyed `YYYY-MM`."""
    out: dict[str, int] = {}
    for order in orders:
        month = order.placed_on.strftime("%Y-%m")
        out[month] = out.get(month, 0) + order_total(order)
    return out
