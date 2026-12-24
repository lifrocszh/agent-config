from .eligibility import reducible
from .models import Order
from .money import pct_of


def coupon_amount(order: Order) -> int:
    """Cents the coupon takes off the order."""
    base = sum(i.unit_cents * i.quantity for i in order.items if reducible(i))
    return pct_of(base, order.coupon_pct)
