# Ticket 27: Gift wrapping

1. A line item can be gift wrapped. Wrapping costs 250 cents per unit, with a maximum of 1000 cents per line.
2. The fee is part of the order total. The coupon does not reduce the fee.
3. The fee does not count towards free shipping.
4. `shop.cli.show` adds a second line, `wrapping: <cents>`, when the order has a wrapping fee.
5. Orders without wrapping keep their totals. The sales by SKU report stays goods only, and the fee is never refunded.
