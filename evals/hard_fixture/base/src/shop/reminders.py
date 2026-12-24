from datetime import timedelta

from . import clock
from .models import Order

REMIND_AFTER = timedelta(days=14)


def due_reminders(orders: list[Order]) -> list[str]:
    """Ids of orders old enough for a payment reminder."""
    return [o.id for o in orders if clock.today() - o.placed_on >= REMIND_AFTER]
