from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class LineItem:
    sku: str
    unit_cents: int
    quantity: int
    wrapped: bool = False


@dataclass(frozen=True)
class Order:
    id: str
    items: tuple[LineItem, ...]
    coupon_pct: int = 0
    placed_on: date = date(2025, 12, 1)
