from .models import Order
from .pricing import line_total, order_total
from .tax import add_tax


def invoice_lines(order: Order) -> list[tuple[str, int]]:
    """Lines as printed. They add up to the pre-tax total before the coupon."""
    return [(i.sku, line_total(i)) for i in order.items]


def invoice_footer(order: Order) -> int:
    return add_tax(order_total(order))
