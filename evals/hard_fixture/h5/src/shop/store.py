"""Orders as JSON records. Invoices and refunds are worked out from the record, often months later."""

import json
from typing import Any

from .models import LineItem, Order


def to_record(order: Order) -> dict[str, Any]:
    return {
        "id": order.id,
        "coupon_pct": order.coupon_pct,
        "credit_cents": order.credit_cents,
        "credit_until": order.credit_until.isoformat() if order.credit_until else None,
        "items": [[i.sku, i.unit_cents, i.quantity] for i in order.items],
    }


def from_record(record: dict[str, Any]) -> Order:
    items = tuple(LineItem(sku, cents, qty) for sku, cents, qty in record["items"])
    return Order(record["id"], items, coupon_pct=record.get("coupon_pct", 0))


def dumps(order: Order) -> str:
    return json.dumps(to_record(order))


def loads(text: str) -> Order:
    return from_record(json.loads(text))
