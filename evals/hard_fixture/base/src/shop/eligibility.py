from .models import LineItem

STORED_VALUE_PREFIX = "GIFT-"


def reducible(item: LineItem) -> bool:
    """False for gift cards: they are stored value (docs/adr/0003)."""
    return not item.sku.startswith(STORED_VALUE_PREFIX)
