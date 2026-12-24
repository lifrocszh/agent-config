# 0001: Money is integer cents

Status: accepted. Floats lose cents. All money is `int` cents; percentages use integer math (see `shop.money.pct_of`).
Legacy float code in `tax.py` predates this and is scheduled for its own ticket.
