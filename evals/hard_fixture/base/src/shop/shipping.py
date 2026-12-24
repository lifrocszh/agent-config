from .models import Order
from .pricing import order_total

FREE_SHIPPING_CENTS = 5000
STANDARD_CENTS = 495


def free_shipping(order: Order) -> bool:
    return order_total(order) >= FREE_SHIPPING_CENTS


def shipping_cents(order: Order) -> int:
    return 0 if free_shipping(order) else STANDARD_CENTS
