"""Shipping labels. The printer's code field holds exactly ten characters."""

CODE_WIDTH = 10


def label_code(order_id: str) -> str:
    return order_id[:CODE_WIDTH].ljust(CODE_WIDTH)


def label(order_id: str, address: str) -> str:
    return f"{label_code(order_id)}|{address}"
