import pytest

from shop import pricebook


@pytest.fixture(autouse=True)
def _fresh_prices():
    pricebook._cache.clear()  # keep tests independent
