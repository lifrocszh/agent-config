# 0004: One clock

Status: accepted. Only `shop.clock` reads the system clock. Everything else calls `clock.today()` or `clock.now()`, so
tests can set the date and scripts and server agree on UTC.
