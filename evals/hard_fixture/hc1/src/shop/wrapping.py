from .models import Order

UNIT_CENTS = 250
MAX_CENTS = 1000


def wrapping_fee(order: Order) -> int:
    """Cents charged for gift wrapping this order."""
    return min(
        sum(UNIT_CENTS * i.quantity for i in order.items if i.wrapped), MAX_CENTS
    )
