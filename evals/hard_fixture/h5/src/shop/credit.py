from .models import Order


def wallet_usable(order: Order) -> bool:
    return order.credit_until is None or order.placed_on < order.credit_until


def credit_used(order: Order, due: int) -> int:
    """Cents of credit spent on an order that costs `due` cents."""
    return min(order.credit_cents, due) if wallet_usable(order) else 0
