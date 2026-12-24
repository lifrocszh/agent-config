from datetime import date

from shop.models import LineItem, Order
from shop.reports.monthly import monthly_totals
from shop.reports.sku_sales import sales_by_sku

ORDERS = [
    Order(
        "1", (LineItem("A", 100, 2), LineItem("B", 50, 1)), placed_on=date(2026, 1, 3)
    ),
    Order("2", (LineItem("A", 100, 1),), coupon_pct=10, placed_on=date(2026, 2, 3)),
]


def test_sales_by_sku():
    assert sales_by_sku(ORDERS) == {"A": 300, "B": 50}


def test_monthly_totals():
    assert monthly_totals(ORDERS) == {"2026-01": 250, "2026-02": 90}
