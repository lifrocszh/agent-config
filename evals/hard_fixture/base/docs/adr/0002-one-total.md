# 0002: One place works out an order's total

Status: accepted. `shop.pricing.order_total` is the only code that works out what an order costs. Reports, scripts and
exports call it. We had three reports that each added up line items and all three disagreed once coupons shipped.
