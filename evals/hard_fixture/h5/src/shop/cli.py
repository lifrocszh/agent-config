from datetime import date

from .models import Order
from .pricing import order_total


def show(order: Order) -> str:
    text = f"{order.id}: {order_total(order, include_tax=True)}"
    if order.credit_cents and order.credit_until:
        text += f" (credit good for {(order.credit_until - date.today()).days} days)"
    return text
