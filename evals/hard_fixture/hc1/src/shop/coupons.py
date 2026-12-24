from .money import pct_of


def coupon_amount(subtotal: int, pct: int) -> int:
    """Cents the coupon takes off."""
    return pct_of(subtotal, pct)
