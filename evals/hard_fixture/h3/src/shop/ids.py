def order_id(seq: int) -> str:
    """Public id for the order with sequence number `seq`. Padded, so ids sort as text."""
    return f"SO-{seq:08d}"
