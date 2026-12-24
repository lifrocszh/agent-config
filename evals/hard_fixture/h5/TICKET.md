# Ticket 33: Store credit

1. An order can carry store credit in cents. The credit comes off after the coupon and before tax.
2. Credit never takes the total below zero. Only the part that is needed is used.
3. Credit can have a last day. It can be used on orders placed up to and including that day.
4. The invoice has its own line for the credit used, as a negative amount.
5. `shop.cli.show` says how many days the credit is still good for.
6. Orders without credit keep their totals. Refunds and shipping rules do not change in this ticket.
