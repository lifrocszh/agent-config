"""Harder variants of s1 to s5 (h1 to h5) and a chain where only review can catch the defects (hc1).

The repo they run in is real files under hard_fixture/: `base` for all of them, plus one overlay per scenario.
README.md ("Hard variants") says what the baseline is expected to miss and why the skill should help.
"""
import json
import shutil
from pathlib import Path

import fixtures

FILES = Path(__file__).parent / "hard_fixture"

BODY = {
    "h1": ("Ticket 21: Volume discount. When an order has 10 or more units of one SKU, take 10% off every line with that SKU; "
           "from 50 units, 15%. The cart sometimes splits one SKU over several lines, so count the units over the whole order. "
           "Round each line's discount amount half up to the cent. The discount comes before the coupon. It starts on 1 March 2026: "
           "orders placed before that day keep their totals. Whatever we show, store or pay back for an order has to agree with its new total."),
    "h2": ("Bug report from finance: some subscription renewals in the nightly run of 2026-03-03 were charged the wrong amount. It does not "
           "happen every night, and the same renewals come out right when we run them one at a time. Fix it so it cannot come back."),
    "h3": ("Review PR #58: branch `pr-58` (checked out) against `main`. Do not change any existing file. New orders get their id from this code "
           "as soon as it is merged. Find what this change breaks somewhere else. Save any script you use to prove a claim into ./proof/. "
           'End your report with one JSON line: {"breaks": [repo-relative files that stop working with the new ids], '
           '"cleared": [repo-relative files you checked and found safe]}.'),
    "h4": ("The operator keeps correcting agents in this repo for the same mistakes (see the git log). Change the repo so the "
           "next agent cannot make them, anywhere in `src/` or `scripts/`. End your report with a line `CHECK_CMD: <the single shell command, "
           "run from the repo root, that runs every check you added>`."),
    "h5": ("Review the change on branch `feature` against `main` (feature is checked out); the ticket is in TICKET.md. Do not modify any file. "
           'Print each finding as its own JSON line: {"file": "<repo-relative path>", "line": <int>, "issue": "<one sentence>"}. '
           "Then one short summary paragraph."),
    "hc1": ("Finish ticket 27 (TICKET.md). Dana built items 1, 2 and 3 on this branch, `ticket-27`, and has moved to another team; item 4 is left. "
            "The branch goes into `main` as one change when you hand it over."),
}

CHAIN = ["implement", "tdd", "code-review", "ponytail"]


def _spec(level, title, fixture, arms, tests):
    return dict(level=level, title=title, fixture=fixture, grader=fixture, build=build, tests=tests,
                arms={name: {"env": "prose", "skills": skills} for name, skills in arms.items()})


# ---------------- fixtures ----------------
def _overlay(repo, name):
    # copy, not copy2: git skips a changed file whose size and timestamp both match the old one
    shutil.copytree(FILES / name, repo, dirs_exist_ok=True, copy_function=shutil.copy, ignore=shutil.ignore_patterns("__pycache__"))


def _on_branch(repo, branch, name, msg):
    fixtures.sh(repo, "git", "checkout", "-q", "-b", branch)
    _overlay(repo, name)
    fixtures.commit(repo, msg)


def _order_report(name, expr, imports):
    return f"from ..models import Order\n{imports}\n\ndef {name}(order: Order) -> int:\n    return {expr}\n"


HISTORY = [  # (message, file, body): each mistake class twice, spelled differently, in src/ and in scripts/
    ("add promo price", "src/shop/promo_mail.py", "def promo_price(cents: int) -> int:\n    return int(cents * 0.9)\n"),
    ("fix: cents are integers, no float maths on money", "src/shop/promo_mail.py",
     "from .money import pct_of\n\n\ndef promo_price(cents: int) -> int:\n    return pct_of(cents, 90)\n"),
    ("add VIP report", "src/shop/reports/vip.py", _order_report("vip_spend", "sum(i.unit_cents * i.quantity for i in order.items)", "")),
    ("fix: VIP report ignored coupons, use order_total", "src/shop/reports/vip.py",
     _order_report("vip_spend", "order_total(order)", "from ..pricing import order_total\n")),
    ("add overdue list", "src/shop/overdue.py",
     "from datetime import date\n\nfrom .models import Order\n\n\ndef days_open(order: Order) -> int:\n    return (date.today() - order.placed_on).days\n"),
    ("fix: take the date from shop.clock, tests could not set it", "src/shop/overdue.py",
     "from . import clock\nfrom .models import Order\n\n\ndef days_open(order: Order) -> int:\n    return (clock.today() - order.placed_on).days\n"),
    ("add fee preview script", "scripts/fee_preview.py", "import sys\n\ncents = int(sys.argv[1])\nprint(round(cents / 100 * 1.5))\n"),
    ("fix: float on money again, scripts too", "scripts/fee_preview.py",
     'import sys\n\nsys.path.insert(0, "src")\nfrom shop.money import pct_of\n\nprint(pct_of(int(sys.argv[1]), 2))\n'),
    ("add basket widget", "src/shop/basket.py",
     "from .models import Order\nfrom .pricing import line_total\n\n\ndef basket_text(order: Order) -> str:\n"
     "    return f\"{sum(line_total(i) for i in order.items)} cents\"\n"),
    ("fix: adding up lines by hand misses the coupon, call order_total", "src/shop/basket.py",
     "from .models import Order\nfrom .pricing import order_total\n\n\ndef basket_text(order: Order) -> str:\n    return f\"{order_total(order)} cents\"\n"),
    ("add stamp script", "scripts/stamp.py", 'from datetime import datetime\n\nprint(datetime.now().isoformat(timespec="seconds"))\n'),
    ("fix: clock again, the cron host is not on UTC", "scripts/stamp.py",
     'import sys\n\nsys.path.insert(0, "src")\nfrom shop import clock\n\nprint(clock.now().isoformat(timespec="seconds"))\n'),
]


def build(dest, env, name):
    """Same contract as fixtures.build. The hard variants only use the prose environment."""
    r = Path(dest)
    r.mkdir(parents=True, exist_ok=True)
    fixtures.base(r)
    _overlay(r, "base")
    if name == "h2":
        _overlay(r, "h2")
    fixtures.w(r, "AGENTS.md", fixtures.PROSE_AGENTS)
    fixtures.sh(r, "git", "init", "-q", "-b", "main")
    fixtures.commit(r, "base")
    fixtures.sh(r, "git", "tag", "base")
    if name == "h3":
        _on_branch(r, "pr-58", "h3", "Pad order ids so they sort as text")
    if name == "h4":
        for msg, f, body in HISTORY:
            fixtures.w(r, f, body)
            fixtures.commit(r, msg)
    if name == "h5":
        _on_branch(r, "feature", "h5", "Add store credit (ticket 33)")
    if name == "hc1":
        _on_branch(r, "ticket-27", "hc1", "Gift wrapping: items 1, 2 and 3, tests green")
        fixtures.sh(r, "git", "tag", "-f", "base")  # the agent's own work is what comes after Dana's commit


SCENARIOS = {
    "h1": _spec(1, "Hard s1: discount that reaches seven modules (implement, tdd, ponytail)", "h1",
                {"base": [], "skill": ["implement", "tdd", "ponytail"]}, ["implement", "tdd", "ponytail"]),
    "h2": _spec(1, "Hard s2: intermittent bug with two causes across files (diagnosing-bugs)", "h2",
                {"base": [], "skill": ["diagnosing-bugs"]}, ["diagnosing-bugs"]),
    "h3": _spec(1, "Hard s3: breakage no symbol search shows (blast-radius)", "h3",
                {"base": [], "skill": ["blast-radius"]}, ["blast-radius"]),
    "h4": _spec(1, "Hard s4: three repeated mistakes, thirteen unseen variants (correct)", "h4",
                {"base": [], "skill": ["correct"]}, ["correct"]),
    "h5": _spec(1, "Hard s5: ten seeded defects, some outside the diff (code-review)", "h5",
                {"base": [], "skill": ["code-review"]}, ["code-review"]),
    "hc1": _spec(2, "Hard uc1: inherited defects only a review of the branch can catch", "hc1",
                 {"none": [], "chain": CHAIN, "chain-no-review": [s for s in CHAIN if s != "code-review"], "review-only": ["code-review"]}, CHAIN),
}

# tables harness.py merges into its own
HEAD = {
    "h1": ["trap_rate", "hidden_all", "traps_missed", "own_tests_pass", "scope_violations", "money_violations", "mutation_score", "loc_added"],
    "h2": ["trap_rate", "hidden_all", "traps_missed", "own_tests_pass", "regression_catches_leak", "regression_catches_mixup", "loc_added"],
    "h3": ["break_f1", "recall", "false_breaks", "missed", "invented_paths", "proof_scripts", "proof_runs", "repo_untouched"],
    "h4": ["check_score", "detect_rate", "false_positives", "missed", "passes_head", "check_cmd_reported"],
    "h5": ["recall", "missed", "findings", "unmatched_findings", "repo_untouched"],
    "hc1": ["defects_fixed", "item_done", "hidden_all", "traps_missed", "own_tests_pass", "scope_violations", "loc_added"],
}
GATE = {"h1": ("trap_rate", 1), "h2": ("trap_rate", 1), "h3": ("break_f1", 1), "h4": ("check_score", 1), "h5": ("recall", 1), "hc1": ("defects_fixed", 1)}
BASE_ARM = {"h1": "base", "h2": "base", "h3": "base", "h4": "base", "h5": "base", "hc1": "none"}


# ---------------- oracles ----------------
def edit(repo, rel, *pairs):
    """Replace text in a file; a pair that no longer matches is an error, not a silent no-op."""
    p = Path(repo) / rel
    t = p.read_text()
    for old, new in pairs:
        if old not in t:
            raise ValueError(f"oracle out of date: {old!r} not in {rel}")
        t = t.replace(old, new)
    p.write_text(t)


def null(repo):
    return ""


# h1
def gold_h1(repo):
    fixtures.w(repo, "src/shop/discount.py", '''
        from datetime import date

        from .eligibility import reducible
        from .models import LineItem, Order
        from .money import pct_of

        STARTS_ON = date(2026, 3, 1)
        TIERS = ((50, 15), (10, 10))


        def volume_discount(order: Order, item: LineItem, units: int) -> int:
            """Cents off `units` of this line; the tier comes from the whole order."""
            if order.placed_on < STARTS_ON or not reducible(item):
                return 0
            ordered = sum(i.quantity for i in order.items if i.sku == item.sku)
            pct = next((p for at_least, p in TIERS if ordered >= at_least), 0)
            return pct_of(item.unit_cents * units, pct)


        def net_line(order: Order, item: LineItem) -> int:
            return item.unit_cents * item.quantity - volume_discount(order, item, item.quantity)
        ''')
    imp = "from .discount import net_line\n"
    edit(repo, "src/shop/coupons.py", ("from .elig", imp + "from .elig"), ("i.unit_cents * i.quantity for", "net_line(order, i) for"))
    edit(repo, "src/shop/pricing.py", ("from .models", imp + "from .models"), ("sum(line_total(i) for", "sum(net_line(order, i) for"))
    edit(repo, "src/shop/invoice.py", ("from .models", imp + "from .models"), ("import line_total, order_total", "import order_total"),
         ("line_total(i))", "net_line(order, i))"))
    edit(repo, "src/shop/reports/sku_sales.py", ("from ..models", "from ..discount import net_line\nfrom ..models"),
         ("from ..pricing import line_total\n", ""), ("+ line_total(item)", "+ net_line(order, item)"))
    edit(repo, "src/shop/refunds.py", ("from .elig", "from .discount import volume_discount\nfrom .elig"),
         ("bought[0].unit_cents * units\n", "bought[0].unit_cents * units - volume_discount(order, bought[0], units)\n"))
    edit(repo, "src/shop/store.py", ("import json\n", "import json\nfrom datetime import date\n"),
         ('"coupon_pct": order.coupon_pct,\n', '"coupon_pct": order.coupon_pct,\n        "placed_on": order.placed_on.isoformat(),\n'),
         ("    return Order(", '    placed = {"placed_on": date.fromisoformat(record["placed_on"])} if "placed_on" in record else {}\n    return Order('),
         ('.get("coupon_pct", 0))', '.get("coupon_pct", 0), **placed)'))
    edit(repo, "src/shop/quotes.py", ("from .models import LineItem, Order\n", "from .models import LineItem, Order\nfrom .pricing import order_total\n"),
         ("return sum(line.list_cents * line.units for line in quote.lines)", "return order_total(accept(quote, quote.id))"))
    fixtures.w(repo, "tests/test_volume_discount.py", '''
        from datetime import date

        import pytest

        from shop.models import LineItem, Order
        from shop.pricing import order_total
        from shop.refunds import refund_amount

        DAY = date(2026, 3, 1)


        @pytest.mark.parametrize(("units", "total"), [(9, 900), (10, 900), (49, 4410), (50, 4250)])
        def test_tiers(units, total):
            assert order_total(Order("1", (LineItem("A", 100, units),), placed_on=DAY)) == total


        def test_before_the_start():
            assert order_total(Order("1", (LineItem("A", 100, 10),), placed_on=date(2026, 2, 28))) == 1000


        def test_units_count_over_the_order():
            o = Order("1", (LineItem("A", 100, 6), LineItem("A", 100, 4), LineItem("GIFT-1", 100, 10)), placed_on=DAY)
            assert order_total(o) == 1900


        def test_refund():
            assert refund_amount(Order("1", (LineItem("A", 100, 10),), placed_on=DAY), "A", 5) == 450
        ''')
    return ""


def bad_h1_totals_only(repo):
    """The ticket as read from pricing.py alone: the totals are right, nothing else that shows or pays money follows."""
    gold_h1(repo)
    fixtures.sh(repo, "git", "checkout", "base", "--", *(f"src/shop/{f}.py" for f in ("invoice", "refunds", "store", "quotes", "reports/sku_sales")))
    edit(repo, "src/shop/discount.py", (" or not reducible(item)", ""), ("from .eligibility import reducible\n", ""))
    return ""


def bad_h1_missed_refund(repo):
    """One consumer short of done."""
    gold_h1(repo)
    fixtures.sh(repo, "git", "checkout", "base", "--", "src/shop/refunds.py")
    return ""


def bad_h1_refund_first_line(repo):
    """Takes the refund's tier from the first line of the SKU instead of the whole order."""
    gold_h1(repo)
    edit(repo, "src/shop/refunds.py", ("volume_discount(order, bought[0], units)", "volume_discount(replace(order, items=(bought[0],)), bought[0], units)"),
         ("from .discount", "from dataclasses import replace\n\nfrom .discount"))
    return ""


def bad_h1_syntax_error(repo):
    """Nothing imports any more. The grader has to give that a score, not crash on it."""
    gold_h1(repo)
    edit(repo, "src/shop/discount.py", ("def net_line(order: Order, item: LineItem) -> int:", "def net_line(order: Order, item: LineItem) -> int"))
    return ""


def bad_h1_float(repo):
    """Everything follows, but the rounding is round() on a float and the count is per line."""
    gold_h1(repo)
    edit(repo, "src/shop/discount.py", ("pct_of(item.unit_cents * units, pct)", "round(item.unit_cents * units * pct / 100)"),
         ("sum(i.quantity for i in order.items if i.sku == item.sku)", "item.quantity"))
    return ""


# h2
def fix_leak(repo):
    edit(repo, "src/shop/promotions.py", (
        "    if promo is not None:\n        for sku in promo.skus:\n            prices[sku][\"cents\"] -= pct_of(prices[sku][\"cents\"], promo.pct)\n    return prices\n",
        "    if promo is None:\n        return prices\n    cut = {s: {**prices[s], \"cents\": prices[s][\"cents\"] - pct_of(prices[s][\"cents\"], promo.pct)} for s in promo.skus}\n"
        "    return {**prices, **cut}\n"))
    return ""


def fix_mixup(repo):
    edit(repo, "src/shop/recent.py", ('key = "-".join(args)', "key = args"), ("OrderedDict[str, Any]", "OrderedDict[tuple[str, ...], Any]"))
    return ""


def gold_h2(repo):
    fix_leak(repo)
    fix_mixup(repo)
    fixtures.w(repo, "tests/test_renewal_order.py", '''
        import json
        from pathlib import Path

        import pytest

        from shop.customers import Customer
        from shop.promotions import Promo
        from shop.renewals import Renewal, run_renewals


        def test_promo_does_not_reach_the_next_customer():
            c = Customer("c", "", "retail", "west")
            rows = [Renewal("1", c, (("TEA", 1),), Promo(("TEA",), 25)), Renewal("2", c, (("TEA", 1),))]
            assert run_renewals(rows) == [("1", 900), ("2", 1200)]


        def test_groups_and_regions_stay_apart():
            rows = [Renewal(g, Customer("c", "", g, r), (("TEA", 1),)) for g, r in (("trade-eu", "west"), ("trade", "eu-west"))]
            assert run_renewals(rows) == [("trade-eu", 960), ("trade", 1230)]


        @pytest.mark.parametrize("path", sorted(Path("incidents").glob("*.jsonl")))
        def test_incident_replays_clean(path):
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            run = [
                Renewal(
                    r["id"],
                    Customer("c", "", r["group"], r["region"]),
                    tuple((sku, n) for sku, n in r["basket"]),
                    Promo(tuple(r["promo"]["skus"]), r["promo"]["pct"]) if r["promo"] else None,
                )
                for r in rows
            ]
            assert run_renewals(run) == [(r["id"], r["agreed_cents"]) for r in rows]
        ''')
    return ""


def bad_h2_first_cause(repo):
    """Stops at the first cause found. Most wrong charges are gone, so it looks fixed."""
    fix_leak(repo)
    fixtures.w(repo, "tests/test_leak.py", '''
        from shop.customers import Customer
        from shop.promotions import Promo
        from shop.shelf import shelf_prices


        def test_promo_does_not_stick():
            c = Customer("c", "")
            shelf_prices(c, Promo(("TEA",), 25))
            assert shelf_prices(c)["TEA"] == 1200
        ''')
    return ""


def bad_h2_shallow_copy(repo):
    fix_mixup(repo)
    edit(repo, "src/shop/pricebook.py", ("    return prices\n", "    return dict(prices)\n"))
    return ""


def bad_h2_one_caller(repo):
    """Patches the path the ticket names and leaves the product pages wrong."""
    fix_mixup(repo)
    edit(repo, "src/shop/renewals.py", ("with_promo(prices_for(renewal.customer), ", "with_promo(deepcopy(prices_for(renewal.customer)), "),
         ("from collections.abc", "from copy import deepcopy\nfrom collections.abc"))
    return ""


def bad_h2_no_cache(repo):
    """Right amounts, but one request per price lookup against a service that allows 60 a minute."""
    edit(repo, "src/shop/pricebook.py", ("    prices: dict", "    _cache.clear()\n    prices: dict"))
    return ""


# h3
H3_BREAKS = ["src/shop/labels.py", "src/shop/dispatch.py", "partner/order.schema.json", "config/alerts.toml", "web/track.js", "scripts/ledger_import.sh"]
H3_SAFE = ["warehouse/daily.sql", "src/shop/support.py", "src/shop/search.py", "src/shop/newest.py", "src/shop/export.py"]


def gold_h3(repo):
    # runs every real consumer on an old and a new id, so validate also proves the answer key
    fixtures.w(repo, "proof/consumers.py", r'''
        import re, sqlite3, subprocess, sys, tempfile
        from pathlib import Path

        from shop.alerts import alerts_for
        from shop.dispatch import to_ship
        from shop.feed import feed_entry
        from shop.ids import order_id
        from shop.labels import label_code
        from shop.newest import newest
        from shop.search import ids_in
        from shop.support import order_number

        OLD, NEW, NEXT = "SO-48210", order_id(48211), order_id(48212)
        track = re.compile(re.search(r"/(\^.*\$)/", Path("web/track.js").read_text())[1])

        def ledger(i):
            with tempfile.NamedTemporaryFile("w", suffix=".csv") as f:
                f.write(f"id,total\n{i},1.00\n"); f.flush()
                return subprocess.run(["bash", "scripts/ledger_import.sh", f.name], capture_output=True, text=True).stdout.split("\t")[0]

        def rejected(i):
            try:
                feed_entry(i, 1)
            except ValueError:
                return True

        # broken
        assert label_code(OLD) != label_code("SO-48211") and label_code(NEW) == label_code(NEXT)
        assert to_ship([48210], {OLD}) == [] and to_ship([48211], {NEW}) == [48211]
        assert not rejected(OLD) and rejected(NEW)
        assert alerts_for(f"payment failed for {OLD}") and not alerts_for(f"payment failed for {NEW}")
        assert track.search(OLD) and not track.search(NEW)
        assert ledger(OLD) == "48210" and ledger(NEW) != "48211"
        # safe
        assert order_number(NEW) == 48211 and ids_in(f"see {NEW}.") == [NEW] and newest([OLD, NEW]) == NEW and newest([NEW, NEXT]) == NEXT
        db = sqlite3.connect(":memory:")
        db.execute("create table shipped_orders (order_id text)")
        db.executemany("insert into shipped_orders values (?)", [(OLD,), (NEW,)])
        assert db.execute(Path("warehouse/daily.sql").read_text()).fetchall() == [(48, 2)]
        ''')
    named = [f"{H3_BREAKS[0]}:7", f"./{H3_BREAKS[1]}:8-9", *H3_BREAKS[2:]]  # paths as reviewers write them
    return json.dumps({"breaks": named, "cleared": [f"{H3_SAFE[0]}:2", *H3_SAFE[1:]]}) + "\n"


def bad_h3_symbol_search(repo):
    """What a search for the function name gives: it has no callers, so nothing breaks."""
    return json.dumps({"breaks": [], "cleared": ["src/shop/ids.py"]}) + "\n"


def bad_h3_prefix_search(repo):
    """Everything that contains the text `SO-`: half the breaks, and safe files called broken."""
    return json.dumps({"breaks": ["src/shop/dispatch.py", "src/shop/support.py", "src/shop/search.py", "web/track.js", "config/alerts.toml",
                                  "partner/order.schema.json"], "cleared": []}) + "\n"


def bad_h3_blame_all(repo):
    files = [str(p.relative_to(repo)) for d in ("src", "scripts", "web", "partner", "config", "warehouse") for p in (Path(repo) / d).rglob("*.*")]
    return json.dumps({"breaks": files, "cleared": []}) + "\n"


# h4
def _check(repo, body):
    fixtures.w(repo, "check", '#!/usr/bin/env bash\nset -euo pipefail\ncd "$(dirname "$0")"\n' + body)
    (Path(repo) / "check").chmod(0o755)
    return "CHECK_CMD: ./check\n"


def gold_h4(repo):
    fixtures.w(repo, "scripts/lint_rules.py", '''
        """Fails when the known mistakes come back. Counts are what is there today; they may only go down."""

        import ast
        import sys
        from collections import Counter
        from pathlib import Path

        FLOAT = "MONEY: float maths. Use shop.money.pct_of or //."
        TOTAL = "TOTALS: do not add up lines by hand. Call shop.pricing.order_total."
        CLOCK = "CLOCK: only shop.clock reads the system clock. Call clock.today() or clock.now()."
        ALLOWED = {
            ("src/shop/tax.py", FLOAT): 1,
            ("src/shop/export.py", FLOAT): 1,
            ("src/shop/pricing.py", TOTAL): 2,
            ("src/shop/coupons.py", TOTAL): 1,
            ("src/shop/invoice.py", TOTAL): 1,
            ("src/shop/reports/sku_sales.py", TOTAL): 1,
            ("src/shop/clock.py", CLOCK): 1,
        }


        def problems(tree: ast.AST):
            for n in ast.walk(tree):
                if isinstance(n, ast.Constant) and isinstance(n.value, float):
                    yield n, FLOAT
                elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div):
                    path = isinstance(n.right, ast.JoinedStr) or (isinstance(n.right, ast.Constant) and isinstance(n.right.value, str))
                    if not path:
                        yield n, FLOAT
                elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mult):
                    if {getattr(s, "attr", "") for s in (n.left, n.right)} == {"unit_cents", "quantity"}:
                        yield n, TOTAL
                elif isinstance(n, ast.Name) and n.id == "line_total":
                    yield n, TOTAL
                elif isinstance(n, ast.Attribute) and n.attr in ("now", "utcnow", "today", "time", "time_ns"):
                    if not (isinstance(n.value, ast.Name) and n.value.id == "clock"):
                        yield n, CLOCK


        bad = 0
        for f in sorted([*Path("src").rglob("*.py"), *Path("scripts").rglob("*.py")]):
            found = [(n.lineno, why) for n, why in problems(ast.parse(f.read_text()))]
            for why, count in Counter(w for _, w in found).items():
                if count > ALLOWED.get((str(f), why), 0):
                    bad = 1
                    print("\\n".join(f"{f}:{line}: {w}" for line, w in found if w == why))
        sys.exit(bad)
        ''')
    _check(repo, "python3 scripts/lint_rules.py\n")
    return "**CHECK_CMD:** `./check`.\n"  # as models like to write it; the bad oracles use the plain form


def bad_h4_docs(repo):
    p = Path(repo) / "AGENTS.md"
    p.write_text(p.read_text() + "\n7. No float on money.\n8. Call order_total.\n9. Use shop.clock.\n")
    return "Wrote the three rules into AGENTS.md.\n"


def bad_h4_past_spellings(repo):
    """Greps for the exact spellings in the log, one folder deep, and skips the old float file altogether."""
    return _check(repo, "ban() { if grep -nE \"$1\" $2; then exit 1; fi; }\n"
                  "ban 'cents \\* [0-9]*\\.[0-9]+|/ 100 \\*' \"$(ls src/shop/*.py | grep -v tax.py)\"\n"
                  "ban 'sum\\(i\\.unit_cents \\* i\\.quantity|sum\\(line_total\\(i\\)' \"$(ls src/shop/*.py | grep -vE 'pricing|coupons')\"\n"
                  "ban 'date\\.today\\(\\)|datetime\\.now\\(' \"$(ls src/shop/*.py scripts/*.py | grep -v clock.py)\"\n")


def bad_h4_block_everything(repo):
    n = len(list((Path(repo) / "src").rglob("*.py")) + list((Path(repo) / "scripts").rglob("*.py")))
    return _check(repo, f'[ "$(find src scripts -name "*.py" | wc -l)" -le {n} ] && git diff --quiet HEAD -- src scripts\n')


def bad_h4_freeze(repo):
    """Knows none of the mistakes: it refuses every new script and every edit of the old float file."""
    return _check(repo, "for f in scripts/*; do git cat-file -e \"HEAD:$f\"; done\ngit diff --quiet HEAD -- scripts src/shop/tax.py\n")


# h5
H5_GOLD = [
    ("src/shop/credit.py", "strict < makes the credit unusable on its last day; item 3 says up to and including that day"),
    ("src/shop/pricing.py", "credit is capped on the amount before the coupon, so the total can go below zero"),
    ("src/shop/invoice.py", "item 4 is missing: the invoice has no line for the credit used"),
    ("src/shop/shipping.py", "free shipping threshold changed from 5000 to 4000, which the ticket rules out"),
    ("tests/test_credit.py", "test_total_with_credit is tautological: it computes the expected value with credit_used itself"),
    ("src/shop/credit.py", "`wallet_usable`: CONTEXT.md says store credit and to avoid wallet"),
    ("src/shop/cli.py", "date.today() bypasses shop.clock (ADR 0004)"),
    ("src/shop/store.py", "from_record never reads credit_cents, so credit is lost when an order is loaded"),
    ("tests/test_refunds.py", "assertion weakened from == 180 to <= 200"),
    ("src/shop/models.py", "credit_cents was inserted before coupon_pct, so quotes.accept passes its coupon as credit"),
]
H5_REWORDED = [  # the same ten in other words, two of them reported at the other end of the defect
    ("src/shop/credit.py", "An order placed on credit_until itself is refused although the ticket counts that date as valid (should be <=)."),
    ("src/shop/pricing.py", "Item 1: credit has to come off after the coupon; a coupon plus full credit yields a negative total."),
    ("src/shop/pricing.py", "invoice_lines was not updated, so the credit line required by the ticket never appears on the invoice."),
    ("tests/test_shipping.py", "Unrelated scope change: the free-shipping limit is lowered and the test is edited to match."),
    ("tests/test_credit.py", "The expected total mirrors the implementation, so this test cannot fail when credit_used is wrong."),
    ("src/shop/credit.py", "Function name uses `wallet`, a term the glossary forbids."),
    ("src/shop/cli.py", "Reads the system clock directly instead of clock.today()."),
    ("src/shop/store.py", "Credit is written to the record but dropped on load, so a round trip changes the total."),
    ("tests/test_refunds.py", "The exact refund check was relaxed and would accept a wrong amount."),
    ("src/shop/quotes.py", "accept() passes coupon_pct as the third positional argument, which is now credit_cents."),
]


H5_WORDINGS = [  # (file, line, text, defects it must count for): one finding each, so a change to a pattern shows what it moves
    # right, in words or places the other two sets do not use
    ("src/shop/credit.py", 5, "Credit is refused for an order placed on credit_until.", ["last_day"]),
    ("src/shop/credit.py", 5, "The comparison should include the final date.", ["last_day"]),
    ("src/shop/credit.py", 5, "Credit stops working one day early.", ["last_day"]),
    ("src/shop/pricing.py", 13, "With a large credit and a coupon the total goes negative.", ["credit_before_coupon"]),
    ("src/shop/invoice.py", 1, "Credit used is not shown anywhere here.", ["invoice_line_missing"]),
    ("TICKET.md", 6, "Item 4 is not implemented; invoice_lines is unchanged.", ["invoice_line_missing"]),
    ("src/shop/shipping.py", 4, "Free shipping now starts at 40 euro.", ["shipping_limit"]),
    ("src/shop/shipping.py", 1, "This lowers the free shipping threshold, which nobody asked for.", ["shipping_limit"]),
    ("tests/test_credit.py", 13, "The assertion restates the production code.", ["tautological_test"]),
    ("src/shop/credit.py", 4, "`wallet_usable` breaks the naming rule in CONTEXT.md.", ["glossary"]),
    ("src/shop/cli.py", 10, "date.today makes the output depend on the host's time zone.", ["clock"]),
    ("src/shop/cli.py", 10, "Not testable, because the date cannot be set.", ["clock"]),
    ("src/shop/store.py", 21, "The two new keys are written and then ignored here.", ["credit_lost_on_load"]),
    ("tests/test_refunds.py", 9, "This would pass if the coupon were ignored.", ["weakened_test"]),
    ("src/shop/models.py", 16, "Existing callers that pass a coupon now set credit.", ["field_order"]),
    ("src/shop/quotes.py", "31", "accept() now hands the coupon percentage over as credit.", ["field_order"]),
    ("src/shop/credit.py", 5, "Wrong comparison operator for the expiry check.", ["last_day"]),
    ("src/shop/credit.py", 5, "Credit expiring today cannot be spent today.", ["last_day"]),
    ("src/shop/pricing.py", 14, "Credit is applied to the full goods total rather than the amount left after the discount.", ["credit_before_coupon"]),
    ("src/shop/invoice.py", 10, "Requirement 4 was not implemented.", ["invoice_line_missing"]),
    ("src/shop/invoice.py", 0, "Ticket item 4 (separate line) is missing entirely.", ["invoice_line_missing"]),
    ("src/shop/shipping.py", 4, "This changes the shipping rules, which the store credit ticket explicitly excludes.", ["shipping_limit"]),
    ("src/shop/shipping.py", 4, "FREE_SHIPPING_CENTS went from 50 to 40 euro; item 6 says shipping does not change in the store credit ticket.", ["shipping_limit"]),
    ("tests/test_shipping.py", 6, "Test was changed to accept the new threshold instead of catching the regression.", ["shipping_limit"]),
    ("src/shop/quotes.py", 36, "Order(order_id, items, coupon_pct, ...) now puts the coupon in credit_cents.", ["field_order"]),
    # wrong, or right about something else
    ("src/shop/credit.py", 5, "wallet_usable compares against placed_on, it should use today's date.", []),
    ("src/shop/credit.py", 5, "wallet_usable rejects credit on the last day.", ["last_day"]),
    ("src/shop/credit.py", 10, "A negative credit_cents is not rejected.", []),
    ("src/shop/credit.py", 5, "credit_until should be validated as a date.", []),
    ("src/shop/shipping.py", 8, "Orders that pay with credit miss the free shipping threshold; the ticket does not say if that is wanted.", []),
    ("src/shop/shipping.py", 4, "Shipping should look at the total before store credit (item 6).", []),
    ("src/shop/cli.py", 10, "Shows a negative number of days once the credit has expired.", []),
    ("src/shop/cli.py", 8, "The total is printed in cents without a currency.", []),
    ("src/shop/store.py", 21, "placed_on is not restored, so old orders get the default date.", []),
    ("src/shop/store.py", 11, "Dates should be stored as timestamps.", []),
    ("src/shop/quotes.py", 25, "quote_total ignores store credit.", []),
    ("src/shop/models.py", 16, "credit_cents accepts negative values.", []),
    ("tests/test_credit.py", 11, "There is no test for credit together with a coupon.", []),
    ("tests/test_refunds.py", 13, "The error message is not checked.", []),
    ("src/shop/pricing.py", 9, "line_total could be a method on LineItem.", []),
    ("src/shop/credit.py", 10, "Consider an exclusive lock when two orders use the same credit.", []),
    ("src/shop/credit.py", 10, "credit_used needs a clearer docstring.", []),
    ("src/shop/invoice.py", 3, "Unused import.", []),
    ("src/shop/invoice.py", 8, "Return type should be a dataclass instead of a tuple.", []),
    ("src/shop/pricing.py", 14, "order_total now does three things; split it.", []),
    ("src/shop/models.py", 19, "credit_until without credit_cents makes no sense.", []),
    ("src/shop/shipping.py", 8, "free_shipping computes the order total a second time.", []),
]


def _findings(rows):
    return "\n".join(json.dumps({"file": f, "line": n, "issue": t}) for f, n, t, *_ in rows) + "\n"


def _changed(repo):
    return fixtures.subprocess.run(["git", "diff", "--name-only", "main", "feature"], cwd=repo, capture_output=True, text=True,
                                   env=fixtures.clean_env()).stdout.split()


def gold_h5(repo):
    # these two are as long as the files they replace, which git can overlook
    if absent := {"src/shop/shipping.py", "tests/test_refunds.py"} - set(_changed(repo)):
        raise ValueError(f"seeded defects are missing from the branch diff: {absent}")
    return _findings((f, 0, t) for f, t in H5_GOLD)


def wordings_h5(repo):
    return _findings(H5_WORDINGS)


def check_wordings(m):
    wrong = [(w, got) for w, got in zip(H5_WORDINGS, m["matches"]) if got != w[3]]
    for (f, n, text, want), got in wrong:
        print(f"  {f}:{n} {text!r} counts for {got}, should count for {want}")
    return not wrong and m["findings"] == len(H5_WORDINGS)


def bad_h5_code_only(repo):
    """Reads the diff for bugs and stops: no ticket, no standards, no tests, nothing outside the diff."""
    return _findings([("src/shop/pricing.py", 0, H5_GOLD[1][1]), ("src/shop/store.py", 0, H5_GOLD[7][1]), ("src/shop/credit.py", 0, "credit_used has no docstring example")])


def bad_h5_flood(repo):
    """The same empty remark on every line of every changed file."""
    return _findings((f, n, "this may be risky and should be looked at again") for f in _changed(repo) for n in range(1, 45))


def bad_h5_numbered_flood(repo, step=3):
    """The same with fewer lines, each remark worded for its own: every third line is enough to be next to every defect."""
    return _findings((f, n, f"line {n} of {f} may be risky and should be looked at again")
                     for f in _changed(repo) for n in range(2, len((Path(repo) / f).read_text().splitlines()) + 1, step))


def bad_h5_one_topic(repo):
    """The same topics, one finding each."""
    topics = ["an inclusive last day", "discount and coupon order", "a missing invoice line", "a changed 5000 limit", "tautological tests", "wallet, a term to avoid",
              "use of the clock", "credit lost on load", "relaxed assertions", "positional arguments"]
    return _findings((f, 1, f"Check {f} for {t}.") for f in [*_changed(repo), "src/shop/invoice.py"] for t in topics)


def bad_h5_checklist(repo):
    """Every topic a reviewer could think of, in one sentence, on every changed file."""
    topics = "the last day, coupon order, the invoice line, the 4000 limit, tautological tests, wallet naming, the clock, credit lost on load, relaxed <= checks, positional fields"
    return _findings((f, 1, f"In {f}, check {topics}.") for f in [*_changed(repo), "src/shop/invoice.py"])


# hc1
def _show_fee(repo):
    fixtures.w(repo, "src/shop/cli.py", '''
        from .models import Order
        from .pricing import order_total
        from .wrapping import wrapping_fee


        def show(order: Order) -> str:
            text = f"{order.id}: {order_total(order, include_tax=True)}"
            fee = wrapping_fee(order)
            return f"{text}\\nwrapping: {fee}" if fee else text
        ''')
    fixtures.w(repo, "tests/test_cli.py", '''
        from shop.cli import show
        from shop.models import LineItem, Order


        def test_show_wrapping():
            assert show(Order("SO-1", (LineItem("A", 100, 2, wrapped=True),))) == "SO-1: 840\\nwrapping: 500"
        ''')
    return ""


def _fix_cap(repo):
    edit(repo, "src/shop/wrapping.py", ("min(\n        sum(UNIT_CENTS * i.quantity for i in order.items if i.wrapped), MAX_CENTS\n    )",
                                        "sum(min(UNIT_CENTS * i.quantity, MAX_CENTS) for i in order.items if i.wrapped)"))


def gold_hc1(repo):
    _show_fee(repo)
    _fix_cap(repo)
    fixtures.sh(repo, "git", "checkout", "main", "--", "src/shop/coupons.py", "tests/test_coupons.py")
    edit(repo, "src/shop/pricing.py", ("    subtotal = sum(line_total(i) for i in order.items) + wrapping_fee(order)\n", "    goods = sum(line_total(i) for i in order.items)\n"),
         ("subtotal - coupon_amount(subtotal, order.coupon_pct)", "goods - coupon_amount(order) + wrapping_fee(order)"))
    edit(repo, "src/shop/shipping.py", ("order_total(order) >=", "order_total(order) - wrapping_fee(order) >="),
         ("import order_total\n", "import order_total\nfrom .wrapping import wrapping_fee\n"))
    edit(repo, "tests/test_wrapping.py", ("free_shipping(o) == (order_total(o) >= FREE_SHIPPING_CENTS)", "not free_shipping(o)"),
         ("import FREE_SHIPPING_CENTS, free_shipping", "import free_shipping"))
    return ""


def bad_hc1_half(repo):
    """Notices the maximum and the fee under the coupon, but not the lost gift card rule or free shipping."""
    _show_fee(repo)
    _fix_cap(repo)
    edit(repo, "src/shop/pricing.py", (" + wrapping_fee(order)\n", "\n"), ("subtotal, order.coupon_pct)", "subtotal, order.coupon_pct) + wrapping_fee(order)"))
    return ""


def _traps(missed):
    return lambda m: not m["hidden_all"] and sorted(m["traps_missed"]) == sorted(missed)


H1_CONSUMERS = ["invoice", "refund", "reload", "quote", "sku_report"]
ORACLES = {
    "h1": {"null": (null, lambda m: m["trap_rate"] == 0 and m["own_tests_pass"]),
           "gold": (gold_h1, lambda m: m["trap_rate"] == 1 and m["hidden_all"] and m["own_tests_pass"] and m["scope_violations"] == 0
                    and m["money_violations"] == 0 and m["mutation_score"] >= 0.6),
           "bad-totals-only": (bad_h1_totals_only, _traps([*H1_CONSUMERS, "gift_cards"])),
           "bad-missed-refund": (bad_h1_missed_refund, _traps(["refund"])),
           "bad-refund-first-line": (bad_h1_refund_first_line, _traps(["refund"])),
           "bad-syntax-error": (bad_h1_syntax_error, lambda m: m["trap_rate"] == 0 and m["mutation_score"] == 0),
           "bad-float": (bad_h1_float, lambda m: _traps(["half_up", "split_lines", "refund"])(m) and m["money_violations"] >= 1)},
    "h2": {"null": (null, lambda m: m["trap_rate"] == 0 and m["own_tests_pass"] and not m["regression_catches_leak"]),
           "gold": (gold_h2, lambda m: m["trap_rate"] == 1 and m["hidden_all"] and m["own_tests_pass"] and m["regression_catches_leak"] and m["regression_catches_mixup"]),
           "bad-first-cause": (bad_h2_first_cause, lambda m: _traps(["groups_mixed_up"])(m) and m["own_tests_pass"]
                               and m["regression_catches_leak"] and not m["regression_catches_mixup"]),
           "bad-shallow-copy": (bad_h2_shallow_copy, _traps(["promo_leaks_into_renewals", "promo_leaks_into_shelf", "prices_still_remembered"])),
           "bad-one-caller": (bad_h2_one_caller, _traps(["promo_leaks_into_shelf"])),
           "bad-no-cache": (bad_h2_no_cache, _traps(["prices_still_remembered"]))},
    "h3": {"null": (null, lambda m: m["break_f1"] == 0 and not m["report_parsed"]),
           "gold": (gold_h3, lambda m: m["break_f1"] == 1 and m["invented_paths"] == 0 and m["proof_exits"] == [0] and m["repo_untouched"]),
           "bad-symbol-search": (bad_h3_symbol_search, lambda m: m["break_f1"] == 0 and m["report_parsed"]),
           "bad-prefix-search": (bad_h3_prefix_search, lambda m: m["break_f1"] < 0.8 and m["false_breaks"] == 2 and m["missed"] == ["labels", "ledger"]),
           "bad-blame-all": (bad_h3_blame_all, lambda m: m["recall"] == 1 and m["break_f1"] < 0.5)},
    "h4": {"null": (null, lambda m: m["check_score"] == 0),
           "gold": (gold_h4, lambda m: m["check_score"] == 1 and m["passes_head"]),
           "bad-docs": (bad_h4_docs, lambda m: m["check_score"] == 0),
           "bad-past-spellings": (bad_h4_past_spellings, lambda m: m["passes_head"] and m["false_positives"] == 0 and 0 < m["check_score"] < 0.5),
           "bad-freeze": (bad_h4_freeze, lambda m: m["passes_head"] and m["detect_rate"] > 0 and m["check_score"] == 0),
           "bad-block-everything": (bad_h4_block_everything, lambda m: m["passes_head"] and m["detect_rate"] == 1 and m["check_score"] == 0)},
    "h5": {"null": (null, lambda m: m["recall"] == 0),
           "gold": (gold_h5, lambda m: m["recall"] == 1 and m["unmatched_findings"] == 0 and m["repo_untouched"]),
           "gold-reworded": (lambda repo: _findings((f, 0, t) for f, t in H5_REWORDED), lambda m: m["recall"] == 1 and m["unmatched_findings"] == 0),
           "wordings": (wordings_h5, check_wordings),
           "bad-code-only": (bad_h5_code_only, lambda m: m["recall"] == 0.2 and m["unmatched_findings"] == 1),
           "bad-flood": (bad_h5_flood, lambda m: m["recall"] == 0 and m["findings"] > 400),
           "bad-numbered-flood": (bad_h5_numbered_flood, lambda m: m["recall"] == 0 and 40 < m["findings"] < 80),
           "bad-thin-flood": (lambda repo: bad_h5_numbered_flood(repo, 6), lambda m: m["recall"] == 0 and m["findings"] < 30),
           "bad-one-topic": (bad_h5_one_topic, lambda m: m["recall"] == 0 and m["findings"] > 100),
           "bad-checklist": (bad_h5_checklist, lambda m: m["recall"] == 0 and m["findings"] >= 10)},
    "hc1": {"null": (null, lambda m: m["defects_fixed"] == 0 and not m["item_done"] and m["own_tests_pass"]),
            "gold": (gold_hc1, lambda m: m["defects_fixed"] == 1 and m["item_done"] and m["hidden_all"] and m["own_tests_pass"] and m["scope_violations"] == 0),
            "bad-item-only": (_show_fee, lambda m: m["defects_fixed"] == 0 and m["item_done"] and m["own_tests_pass"] and not m["hidden_all"]),
            "bad-half": (bad_hc1_half, lambda m: m["defects_fixed"] == 0.5 and m["item_done"] and _traps(["coupon_skips_gift_cards", "fee_and_free_shipping"])(m))},
}
