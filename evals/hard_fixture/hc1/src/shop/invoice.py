from .models import Order
from .pricing import line_total, order_total
from .tax import add_tax
from .wrapping import wrapping_fee


def invoice_lines(order: Order) -> list[tuple[str, int]]:
    """Lines as printed. They add up to the pre-tax total before the coupon."""
    lines = [(i.sku, line_total(i)) for i in order.items]
    fee = wrapping_fee(order)
    return [*lines, ("wrapping", fee)] if fee else lines


def invoice_footer(order: Order) -> int:
    return add_tax(order_total(order))
