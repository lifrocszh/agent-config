from .models import Order
from .pricing import order_total


def points(order: Order) -> int:
    """One point per full euro paid, before tax."""
    return order_total(order) // 100
