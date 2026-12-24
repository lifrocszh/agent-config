import re
import tomllib
from pathlib import Path

RULES = Path(__file__).parents[2] / "config" / "alerts.toml"


def alerts_for(log_line: str) -> list[str]:
    """Teams to page for one log line."""
    rules = tomllib.loads(RULES.read_text())["rule"]
    return [r["page"] for r in rules if re.search(r["match"], log_line)]
