from shop.alerts import alerts_for
from shop.dispatch import to_ship
from shop.feed import feed_entry
from shop.labels import label
from shop.newest import newest
from shop.search import ids_in
from shop.support import order_number


def test_label():
    assert label("SO-48210", "1 Main St") == "SO-48210  |1 Main St"


def test_to_ship():
    assert to_ship([48210, 48211], {"SO-48210"}) == [48211]


def test_feed_entry():
    assert feed_entry("SO-48210", 999)["reference"] == "SO-48210"


def test_alert_pages_payments():
    assert alerts_for("payment failed for SO-48210: card declined") == ["payments"]


def test_reading_ids_back():
    assert order_number(" so-48210 ") == 48210
    assert ids_in("where is SO-48210?") == ["SO-48210"]
    assert newest(["SO-9999", "SO-48210"]) == "SO-48210"
