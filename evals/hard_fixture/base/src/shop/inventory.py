from .models import Order


def units_reserved(orders: list[Order]) -> dict[str, int]:
    out: dict[str, int] = {}
    for order in orders:
        for item in order.items:
            out[item.sku] = out.get(item.sku, 0) + item.quantity
    return out


def short_skus(stock: dict[str, int], orders: list[Order]) -> list[str]:
    reserved = units_reserved(orders)
    return sorted(sku for sku, n in reserved.items() if stock.get(sku, 0) < n)
