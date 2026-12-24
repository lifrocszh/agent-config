from datetime import date
from pathlib import Path


def archive_path(root: str, day: date) -> Path:
    """Where one day's export is kept."""
    return Path(root) / f"{day:%Y}" / f"{day:%m}" / f"orders-{day:%d}.csv"
