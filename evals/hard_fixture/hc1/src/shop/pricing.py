from .coupons import coupon_amount
from .models import LineItem, Order
from .tax import add_tax
from .wrapping import wrapping_fee


def line_total(item: LineItem) -> int:
    return item.unit_cents * item.quantity


def order_total(order: Order, include_tax: bool = False) -> int:
    subtotal = sum(line_total(i) for i in order.items) + wrapping_fee(order)
    total = subtotal - coupon_amount(subtotal, order.coupon_pct)
    return add_tax(total) if include_tax else total
