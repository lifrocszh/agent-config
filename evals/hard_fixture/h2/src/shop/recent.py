from collections import OrderedDict
from collections.abc import Callable
from typing import Any


class RecentCache:
    """Remembers the last `size` results of a slow lookup."""

    def __init__(self, load: Callable[..., Any], size: int) -> None:
        self._load = load
        self._size = size
        self._values: OrderedDict[str, Any] = OrderedDict()

    def get(self, *args: str) -> Any:
        key = "-".join(args)
        if key not in self._values:
            self._values[key] = self._load(*args)
            if len(self._values) > self._size:
                self._values.popitem(last=False)
        self._values.move_to_end(key)
        return self._values[key]

    def clear(self) -> None:
        self._values.clear()
