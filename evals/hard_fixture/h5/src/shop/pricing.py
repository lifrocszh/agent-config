from .coupons import coupon_amount
from .credit import credit_used
from .models import LineItem, Order
from .tax import add_tax


def line_total(item: LineItem) -> int:
    return item.unit_cents * item.quantity


def order_total(order: Order, include_tax: bool = False) -> int:
    goods = sum(line_total(i) for i in order.items)
    total = goods - credit_used(order, goods) - coupon_amount(order)
    return add_tax(total) if include_tax else total
