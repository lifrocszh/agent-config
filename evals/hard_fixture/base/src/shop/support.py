def order_number(text: str) -> int:
    """The sequence number a customer typed, with or without the prefix."""
    return int(text.strip().upper().removeprefix("SO-"))
