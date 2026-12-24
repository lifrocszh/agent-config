"""The only module that reads the system clock (docs/adr/0004). Tests replace `today` and `now`."""

from datetime import UTC, date, datetime


def now() -> datetime:
    return datetime.now(UTC)


def today() -> date:
    return now().date()
