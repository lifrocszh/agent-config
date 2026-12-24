from .eligibility import reducible
from .models import Order
from .money import pct_of


def refund_amount(order: Order, sku: str, units: int) -> int:
    """Pre-tax cents to pay back for `units` of `sku` (docs/refunds.md)."""
    bought = [i for i in order.items if i.sku == sku]
    if units > sum(i.quantity for i in bought):
        raise ValueError(f"order {order.id} has fewer than {units} of {sku}")
    gross = bought[0].unit_cents * units
    return gross - pct_of(gross, order.coupon_pct) if reducible(bought[0]) else gross
