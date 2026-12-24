import re

ORDER_ID = re.compile(r"\bSO-\d+\b")


def ids_in(text: str) -> list[str]:
    """Order ids mentioned in an email."""
    return ORDER_ID.findall(text)
