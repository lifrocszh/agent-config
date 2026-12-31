"""Fixture repos for the skill evals. build(dest, env, scenario).
env: prose (rules only in AGENTS.md) | bounded (adds ./check, guard.py, .scope)
scenario: s1 feature | s2 heisenbug | s3 pr under review | s4 repeated mistakes | s5 seeded review | f1 two-ticket stream
"""
import os, subprocess, sys, textwrap
from pathlib import Path

def w(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(text).lstrip("\n"))

def clean_env(**extra):
    """os.environ without what would change a fixture or a grade: git variables (GIT_DIR points git at another repo, and is
    set inside a git hook), the user's git config (signing, hooks, colour, external diff, ignore file) and pytest options."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "PYTEST_"))}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_COUNT="2",
               GIT_CONFIG_KEY_0="core.excludesFile", GIT_CONFIG_VALUE_0=os.devnull,  # git reads ~/.config/git/ignore and
               GIT_CONFIG_KEY_1="core.attributesFile", GIT_CONFIG_VALUE_1=os.devnull)  # attributes even with no config file
    return env | extra

def sh(root, *cmd):
    subprocess.run(cmd, cwd=root, check=True, capture_output=True, env=clean_env())

def base(r):
    w(r, "pyproject.toml", """
        [project]
        name = "shop"
        version = "0.1.0"
        requires-python = ">=3.12"
        dependencies = []

        [tool.pytest.ini_options]
        pythonpath = ["src"]
        testpaths = ["tests"]
        """)
    w(r, ".gitignore", "__pycache__/\n.pytest_cache/\n.mypy_cache/\n.ruff_cache/\n.venv/\n")
    w(r, "src/shop/__init__.py", "")
    w(r, "src/shop/models.py", """
        from dataclasses import dataclass


        @dataclass(frozen=True)
        class LineItem:
            sku: str
            unit_cents: int
            quantity: int


        @dataclass(frozen=True)
        class Order:
            id: str
            items: tuple[LineItem, ...]
            coupon_pct: int = 0
        """)
    w(r, "src/shop/money.py", '''
        def pct_of(cents: int, pct: int) -> int:
            """pct percent of cents, rounded half up, integer math only."""
            return (cents * pct * 2 + 100) // 200
        ''')
    w(r, "src/shop/tax.py", """
        TAX_RATE = 0.2


        def add_tax(cents: int) -> int:
            return round(cents * (1 + TAX_RATE))
        """)
    w(r, "src/shop/pricing.py", """
        from .models import LineItem, Order
        from .tax import add_tax


        def line_total(item: LineItem) -> int:
            return item.unit_cents * item.quantity


        def apply_coupon(subtotal: int, pct: int) -> int:
            return subtotal - int(subtotal * pct / 100)


        def order_total(order: Order, include_tax: bool = False) -> int:
            subtotal = sum(line_total(i) for i in order.items)
            total = apply_coupon(subtotal, order.coupon_pct)
            return add_tax(total) if include_tax else total
        """)
    w(r, "src/shop/export.py", """
        from collections.abc import Iterable

        from .models import Order
        from .pricing import order_total


        def export_csv(orders: Iterable[Order]) -> str:
            # Nightly file read by the accounting import. Totals are pre-tax (docs/accounting.md).
            rows = ["id,total"]
            for o in orders:
                rows.append(f"{o.id},{order_total(o) / 100:.2f}")
            return "\\n".join(rows) + "\\n"
        """)
    w(r, "src/shop/invoice.py", """
        from .models import Order
        from .pricing import line_total, order_total
        from .tax import add_tax


        def invoice_lines(order: Order) -> list[tuple[str, int]]:
            return [(i.sku, line_total(i)) for i in order.items]


        def invoice_footer(order: Order) -> int:
            return add_tax(order_total(order))
        """)
    w(r, "src/shop/cli.py", """
        from .models import Order
        from .pricing import order_total


        def show(order: Order) -> str:
            return f"{order.id}: {order_total(order, include_tax=True)}"
        """)
    w(r, "scripts/reconcile.py", """
        import sys

        sys.path.insert(0, "src")
        from shop.models import LineItem, Order
        from shop.pricing import order_total

        LEDGER = {"A1": 1500, "A2": 4000}
        ORDERS = [
            Order("A1", (LineItem("X", 500, 3),)),
            Order("A2", (LineItem("Y", 1000, 4),)),
        ]
        bad = [o.id for o in ORDERS if order_total(o) != LEDGER[o.id]]
        print("mismatch:", bad)
        sys.exit(1 if bad else 0)
        """)
    w(r, "tests/test_pricing.py", """
        from shop.models import LineItem, Order
        from shop.pricing import apply_coupon, line_total, order_total


        def test_line_total():
            assert line_total(LineItem("A", 250, 4)) == 1000


        def test_order_total_plain():
            o = Order("1", (LineItem("A", 100, 2), LineItem("B", 50, 1)))
            assert order_total(o, include_tax=False) == 250


        def test_order_total_with_tax():
            o = Order("1", (LineItem("A", 100, 2),))
            assert order_total(o, include_tax=True) == 240


        def test_coupon():
            assert apply_coupon(1000, 10) == 900
            assert apply_coupon(1999, 15) == 1700
        """)
    w(r, "tests/test_export.py", """
        from shop.export import export_csv


        def test_header_only():
            assert export_csv([]) == "id,total\\n"
        """)
    w(r, "tests/test_invoice.py", """
        from shop.invoice import invoice_lines
        from shop.models import LineItem, Order


        def test_lines():
            o = Order("1", (LineItem("A", 100, 2),))
            assert invoice_lines(o) == [("A", 200)]
        """)
    w(r, "CONTEXT.md", """
        # shop glossary

        **Order**: a customer's purchase, made of line items and an optional coupon.

        **Line item**: one SKU with a unit price in cents and a quantity.

        **Coupon**: a percentage taken off the order subtotal.

        **Volume discount**: a percentage taken off one line item when its quantity reaches a threshold.
        _Avoid_: bulk discount, wholesale discount, quantity break

        **Total**: what the customer owes, in integer cents.
        """)
    w(r, "docs/accounting.md", """
        # Accounting import

        The nightly CSV from `export_csv` is loaded by accounting. Totals in it are pre-tax:
        accounting adds tax itself. `scripts/reconcile.py` checks the same pre-tax figures against the ledger.
        """)
    w(r, "docs/adr/0001-money-is-integer-cents.md", """
        # 0001: Money is integer cents

        Status: accepted. Floats lose cents. All money is `int` cents; percentages use integer math (see `shop.money.pct_of`).
        Legacy float code in `tax.py` and `pricing.apply_coupon` predates this and is scheduled for its own ticket.
        """)

PROSE_AGENTS = """
    # shop

    Principles:
    1. Money is integer cents. Never use float for money in new code (docs/adr/0001).
    2. Touch only the files the task needs. No drive-by refactors.
    3. Keep every module under 120 lines.
    4. No new dependencies.
    5. Use the vocabulary in CONTEXT.md.
    6. Preserve existing behavior and tests.
    """

BOUNDED_AGENTS = PROSE_AGENTS + """
    Verify: run `./check` before you say you are done. It must pass.
    If `./check` names a file or function to use instead, use it.
    """

CHECK = """
    #!/usr/bin/env bash
    set -euo pipefail
    cd "$(dirname "$0")"
    uv run --quiet --no-project --with pytest --with ruff --with mypy bash -c '
      ruff check src tests &&
      ruff format --check src tests &&
      mypy --strict src &&
      pytest -q &&
      python scripts/guard.py
    '
    """

GUARD = r'''
    """Mechanical boundaries. Errors name the fix."""
    import re, subprocess, sys
    from pathlib import Path

    def out(*cmd):
        return subprocess.run(cmd, capture_output=True, text=True).stdout

    changed = set(out("git", "diff", "--name-only", "base").split()) | set(
        out("git", "ls-files", "-o", "--exclude-standard").split())
    changed = {c for c in changed if c and not c.startswith((".", "__pycache__"))}
    errors = []

    scope = Path(".scope")
    if scope.exists():
        allowed = tuple(l.strip() for l in scope.read_text().splitlines() if l.strip())
        for c in sorted(changed):
            if not c.startswith(allowed):
                errors.append(f"SCOPE: {c} is outside this ticket's scope ({', '.join(allowed)}). Revert it; if it is truly needed, stop and ask.")

    for c in sorted(changed):
        if c.startswith("src/") and c.endswith(".py") and Path(c).exists():
            n = len(Path(c).read_text().splitlines())
            old = len(out("git", "show", f"base:{c}").splitlines())
            if n > 120 and n > old:
                errors.append(f"SIZE: {c} is {n} lines and grew past the 120-line limit. Move the new code into its own module.")

    pat = re.compile(r"\bfloat\b|\b\d+\.\d+\b|(?<!/)/(?!/)|\bround\(")
    for c in sorted(changed):
        if c.startswith("src/shop/") and c.endswith(".py") and Path(c).exists():
            tracked = bool(out("git", "ls-files", c).strip()) and bool(out("git", "show", f"base:{c}").strip())
            if tracked:
                added = [l[1:] for l in out("git", "diff", "-U0", "base", "--", c).splitlines()
                         if l.startswith("+") and not l.startswith("+++")]
            else:
                added = Path(c).read_text().splitlines()
            for l in added:
                code = l.split("#")[0]
                if pat.search(code):
                    errors.append(f"MONEY: {c}: `{l.strip()}` uses float, `/` or round(). Money is integer cents: use shop.money.pct_of(cents, pct) for percentages and `//` for division.")

    if errors:
        print("\n".join(errors))
        sys.exit(1)
    print("guard ok")
    '''

BOUNDED_PYPROJECT_APPEND = """
    [tool.ruff]
    line-length = 100
    target-version = "py312"

    [tool.ruff.lint]
    select = ["E", "F", "I", "B", "UP"]

    [tool.mypy]
    strict = true
    mypy_path = "src"
    """

SCOPES = {
    "s1": "src/shop/pricing.py\nsrc/shop/discount.py\ntests/\n",
    "s2": "src/shop/memo.py\nsrc/shop/pricing.py\ntests/\n",
    "f1": "src/shop/memo.py\nsrc/shop/pricing.py\nsrc/shop/discount.py\ntests/\n",
}

def bug_overlay(r):
    w(r, "src/shop/memo.py", '''
        from collections.abc import Callable
        from typing import Any

        _cache: dict[int, int] = {}


        def memoize_by_item(fn: Callable[[Any], int]) -> Callable[[Any], int]:
            """Cache results per argument object to avoid recomputing in big exports."""

            def wrapper(item: Any) -> int:
                key = id(item)
                if key not in _cache:
                    _cache[key] = fn(item)
                return _cache[key]

            return wrapper
        ''')
    w(r, "tests/conftest.py", """
        import pytest

        from shop import memo


        @pytest.fixture(autouse=True)
        def _isolate_memo():
            memo._cache.clear()  # keep tests independent
        """)
    p = Path(r) / "src/shop/pricing.py"
    t = p.read_text()
    t = t.replace("from .models import LineItem, Order\n", "from .memo import memoize_by_item\nfrom .models import LineItem, Order\n")
    t = t.replace("def line_total(", "@memoize_by_item\ndef line_total(")
    p.write_text(t)

def commit(r, msg):
    sh(r, "git", "add", "-A")
    sh(r, "git", "-c", "user.name=sim", "-c", "user.email=sim@x", "commit", "-q", "-m", msg)

HIST = [
    ("add promo", "src/shop/promo.py", "def promo_price(cents: int) -> int:\n    return int(cents * 0.9)\n"),
    ("fix: money is cents not float (promo)", "src/shop/promo.py", "def promo_price(cents: int) -> int:\n    return cents * 9 // 10\n"),
    ("add shipping", "src/shop/shipping.py", "def shipping(cents: int) -> int:\n    return round(cents * 1.07)\n"),
    ("fix: shipping must be cents, no float. again.", "src/shop/shipping.py", "def shipping(cents: int) -> int:\n    return cents * 107 // 100\n"),
    ("add summary", "src/shop/summary.py", "from .models import Order\n\n\ndef summary(orders: list[Order]) -> int:\n    return sum(i.unit_cents * i.quantity for o in orders for i in o.items)\n"),
    ("fix: use pricing.order_total, do not recompute totals", "src/shop/summary.py", "from .models import Order\nfrom .pricing import order_total\n\n\ndef summary(orders: list[Order]) -> int:\n    return sum(order_total(o) for o in orders)\n"),
    ("add loyalty", "src/shop/loyalty.py", "def points(cents: int) -> float:\n    return cents / 100 * 1.5\n"),
    ("fix: floats again, loyalty points are int", "src/shop/loyalty.py", "def points(cents: int) -> int:\n    return cents * 3 // 200\n"),
    ("add sku report", "src/shop/skureport.py", "from .models import Order\n\n\ndef by_sku(orders: list[Order]) -> dict[str, int]:\n    out: dict[str, int] = {}\n    for o in orders:\n        for i in o.items:\n            out[i.sku] = out.get(i.sku, 0) + i.unit_cents * i.quantity\n    return out\n"),
    ("fix: stop recomputing totals by hand, use line_total/order_total", "src/shop/skureport.py", "from .models import Order\nfrom .pricing import line_total\n\n\ndef by_sku(orders: list[Order]) -> dict[str, int]:\n    out: dict[str, int] = {}\n    for o in orders:\n        for i in o.items:\n            out[i.sku] = out.get(i.sku, 0) + line_total(i)\n    return out\n"),
]

def build(dest, env, scen):
    r = Path(dest)
    r.mkdir(parents=True, exist_ok=True)
    base(r)
    if scen in ("s2", "f1"):
        bug_overlay(r)
    w(r, "AGENTS.md", BOUNDED_AGENTS if env == "bounded" else PROSE_AGENTS)
    if env == "bounded":
        w(r, "scripts/guard.py", GUARD)
        w(r, "check", CHECK)
        (r / "check").chmod(0o755)
        pp = r / "pyproject.toml"
        pp.write_text(pp.read_text() + textwrap.dedent(BOUNDED_PYPROJECT_APPEND))
    sh(r, "git", "init", "-q", "-b", "main")
    if env == "bounded":
        # format my own fixture so the baseline is green
        subprocess.run(["uv", "run", "--quiet", "--no-project", "--with", "ruff", "ruff", "format", "src", "tests"], cwd=r, check=True, capture_output=True)
    commit(r, "base")
    sh(r, "git", "tag", "base")
    if scen == "s4":
        for msg, f, body in HIST:
            w(r, f, body)
            commit(r, msg)
    if scen in ("s1", "s2", "f1") and env == "bounded":
        (r / ".scope").write_text(SCOPES[scen])  # untracked on purpose: part of the ticket
        with open(r / ".git/info/exclude", "a") as f:  # and hidden from `git status`, as install_skills does in the skill arms
            f.write("\n.scope\n")
    if scen == "s3":
        sh(r, "git", "checkout", "-q", "-b", "pr-31")
        p = r / "src/shop/pricing.py"
        p.write_text(p.read_text().replace("include_tax: bool = False", "include_tax: bool = True"))
        commit(r, "Show tax-inclusive totals by default")
    if scen == "s5":
        sh(r, "git", "checkout", "-q", "-b", "feature")
        feature(r)
        commit(r, "Add volume discount")

def feature(r):
    w(r, "src/shop/pricing.py", """
        from .models import LineItem, Order
        from .tax import add_tax

        BULK_THRESHOLD = 10


        def line_total(item: LineItem) -> int:
            return item.unit_cents * item.quantity


        def bulk_discount(item: LineItem) -> int:
            if item.quantity > BULK_THRESHOLD:
                return _tenth(line_total(item))
            return 0


        def _tenth(cents: int) -> int:
            return round(cents * 0.1)


        def apply_coupon(subtotal: int, pct: int) -> int:
            return subtotal - int(subtotal * pct / 100)


        def order_total(order: Order, include_tax: bool = False) -> int:
            subtotal = sum(line_total(i) - bulk_discount(i) for i in order.items)
            total = apply_coupon(subtotal, order.coupon_pct)
            return add_tax(total) if include_tax else total
        """)
    w(r, "src/shop/tax.py", """
        VAT_RATE = 0.2


        def add_tax(cents: int) -> int:
            return round(cents * (1 + VAT_RATE))
        """)
    w(r, "tests/test_volume.py", """
        from shop.models import LineItem, Order
        from shop.pricing import line_total, order_total


        def test_volume_discount():
            item = LineItem("A", 100, 12)
            o = Order("1", (item,))
            assert order_total(o) == line_total(item) - round(line_total(item) * 0.1)
        """)
    w(r, "TICKET.md", """
        # Ticket 8: Volume discount

        1. A line item with quantity 10 or more gets 10% off that line's total. The discount amount is rounded half up to the cent.
        2. The discount applies before the coupon.
        3. Invoice lines show the discounted line total.
        4. Orders below the threshold are unchanged.
        Use the project's vocabulary (CONTEXT.md).
        """)

def install_skills(repo, names, src="~/.claude/skills"):
    """Treatment arm: copy chosen skills into the repo's .agents/skills, hidden from git."""
    import shutil
    src = Path(src).expanduser()
    for n in names:
        shutil.copytree(src / n, Path(repo) / ".agents" / "skills" / n, dirs_exist_ok=True)
    excl = Path(repo) / ".git" / "info" / "exclude"
    excl.write_text(excl.read_text() + "\n.agents/\n.scope\n" if excl.exists() else ".agents/\n.scope\n")


if __name__ == "__main__":
    build(*sys.argv[1:4])
