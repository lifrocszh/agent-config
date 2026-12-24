"""Outgoing order feed for the marketplace partner."""

import json
import re
from pathlib import Path
from typing import Any

SCHEMA = Path(__file__).parents[2] / "partner" / "order.schema.json"


def feed_entry(order_id: str, total_cents: int) -> dict[str, Any]:
    """The payload, checked against the schema the partner enforces on their side."""
    entry = {"reference": order_id, "total_cents": total_cents}
    for name, rule in json.loads(SCHEMA.read_text())["properties"].items():
        if "pattern" in rule and not re.search(rule["pattern"], str(entry[name])):
            raise ValueError(f"partner rejects {name}={entry[name]!r}")
    return entry
