from collections.abc import Iterable


def to_ship(paid: Iterable[int], shipped_ids: set[str]) -> list[int]:
    """Sequence numbers that are paid and not shipped yet. `shipped_ids` comes from the carrier's report."""
    return [seq for seq in paid if f"SO-{seq}" not in shipped_ids]
