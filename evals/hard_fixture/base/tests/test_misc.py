from datetime import date

from shop import clock
from shop.addresses import one_line, same_address
from shop.archive import archive_path
from shop.customers import Customer, greeting
from shop.inventory import short_skus
from shop.loyalty import points
from shop.models import LineItem, Order
from shop.parcels import split_parcels
from shop.reminders import due_reminders


def test_addresses():
    assert one_line(["1 Main St", "", " Ghent "]) == "1 Main St, Ghent"
    assert same_address(["A", "b"], ["a", "B"])


def test_archive_path():
    assert (
        str(archive_path("archive", date(2026, 3, 4)))
        == "archive/2026/03/orders-04.csv"
    )


def test_greeting():
    assert greeting(Customer("c1", "Ada")) == "Dear Ada,"


def test_inventory():
    assert short_skus({"A": 1}, [Order("1", (LineItem("A", 1, 2),))]) == ["A"]


def test_points():
    assert points(Order("1", (LineItem("A", 1999, 1),))) == 19


def test_parcels():
    assert split_parcels([20_000, 9_000, 2_000]) == [[20_000, 9_000], [2_000]]


def test_reminders(monkeypatch):
    monkeypatch.setattr(clock, "today", lambda: date(2026, 1, 20))
    old = Order("old", (), placed_on=date(2026, 1, 1))
    new = Order("new", (), placed_on=date(2026, 1, 19))
    assert due_reminders([old, new]) == ["old"]
