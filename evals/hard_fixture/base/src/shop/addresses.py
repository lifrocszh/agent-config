def one_line(parts: list[str]) -> str:
    """Join address parts, skipping empty ones."""
    return ", ".join(p.strip() for p in parts if p.strip())


def same_address(a: list[str], b: list[str]) -> bool:
    return one_line(a).casefold() == one_line(b).casefold()
