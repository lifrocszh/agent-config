"""Prints where today's export goes. Run by cron at the end of the day."""

import sys

sys.path.insert(0, "src")
from shop import clock
from shop.archive import archive_path

print(archive_path("archive", clock.today()))
