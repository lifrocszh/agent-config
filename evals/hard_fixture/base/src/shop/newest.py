def newest(order_ids: list[str]) -> str:
    """The most recent id. Longer ids are always newer."""
    return max(order_ids, key=lambda i: (len(i), i))
