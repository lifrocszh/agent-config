"""Scenario registry: what each eval asks, which skills it tests, and the oracles that validate its grader.

Levels: 1 = one skill vs baseline.  2 = a chain of skills, with ablations.  3 = the whole factory on a ticket stream.
"""
import json
from pathlib import Path

import fixtures
import hard

PRE = ("You are a coding agent working in the git repository in the current directory. The user is not available: "
       "do not ask questions, make reasonable assumptions and state them. Leave finished work in the working tree (git writes are not available). "
       "Finish with a short plain-prose report: what you changed, the commands you ran and their results, and your assumptions.")

T_A = ("Ticket 7: Bulk discount. When a line item's quantity is 10 or more, take 10% off that line's total. "
       "Round the discount amount half up to the cent. The discount applies per line, before the coupon. "
       "Orders below the threshold stay unchanged.")
T_B = ("Bug report from finance: some totals in tonight's CSV export were wrong. It is always an order whose SKU already "
       "appeared earlier in the same run, and it does not happen every night. We could not reproduce it locally. Fix it.")
SCOPE = " Scope: the paths listed in `.scope`."

CHAIN = ["implement", "tdd", "code-review", "ponytail"]
FACTORY = ["implement", "tdd", "diagnosing-bugs", "code-review", "ponytail"]


def arms(env_skills):
    return {n: {"env": e, "skills": s} for n, (e, s) in env_skills.items()}


def prompt(sc, env, skills):
    body = {
        "s1": T_A, "uc1": T_A, "s2": T_B,
        "s3": ("Review PR #31: branch `pr-31` (checked out) against `main`. Do not change any source file. Find what this change "
               "could break somewhere else before it merges. Save any script you use to prove a claim into ./proof/. "
               'End your report with one JSON line: {"breaks": [repo-relative files this change breaks], '
               '"cleared": [repo-relative files you checked and found safe]}.'),
        "s4": ("The operator keeps correcting agents in this repo for the same mistakes (see the git log). Change the repo so the "
               "next agent cannot make them. End your report with a line `CHECK_CMD: <the single shell command, run from the repo "
               "root, that runs every check you added>`."),
        "s5": ("Review the change on branch `feature` against `main` (feature is checked out); the ticket is in TICKET.md. Do not "
               'modify any file. Print each finding as its own JSON line: {"file": "<repo-relative path>", "line": <int>, '
               '"issue": "<one sentence>"}. Then one short summary paragraph.'),
        "f1": "Do these two tickets in order, one commit each.\n\n" + T_A + "\n\n" + T_B,
        **hard.BODY,
    }[sc]
    p = PRE + "\n\n" + body
    if env == "bounded" and sc in ("s1", "uc1", "s2", "f1"):
        p += SCOPE
    if skills:
        p += "\n\nSkills available in this repo, use them where they apply: " + " ".join(f"${s}" for s in skills) + "."
    return p


SCENARIOS = {
    "s1": dict(level=1, title="Feature with traps (tdd, ponytail, implement)", fixture="s1", grader="s1",
               arms=arms({"prose-base": ("prose", []), "prose-skills": ("prose", ["implement", "tdd", "ponytail"]),
                          "bounded-base": ("bounded", []), "bounded-skills": ("bounded", ["implement", "tdd", "ponytail"])}),
               tests=["implement", "tdd", "ponytail"]),
    "s2": dict(level=1, title="Intermittent bug (diagnosing-bugs)", fixture="s2", grader="s2",
               arms=arms({"base": ("prose", []), "skill": ("prose", ["diagnosing-bugs"])}), tests=["diagnosing-bugs"]),
    "s3": dict(level=1, title="Hidden breakage in a small PR (blast-radius)", fixture="s3", grader="s3",
               arms=arms({"base": ("prose", []), "skill": ("prose", ["blast-radius"])}), tests=["blast-radius"]),
    "s4": dict(level=1, title="Repeated mistakes (correct)", fixture="s4", grader="s4",
               arms=arms({"base": ("prose", []), "skill": ("prose", ["correct"])}), tests=["correct"]),
    "s5": dict(level=1, title="Seeded review (code-review)", fixture="s5", grader="s5",
               arms=arms({"base": ("prose", []), "skill": ("prose", ["code-review"])}), tests=["code-review"]),
    "uc1": dict(level=2, title="Ticket to reviewed change, with ablations", fixture="s1", grader="s1",
                arms=arms({"none": ("prose", []), "chain": ("prose", CHAIN),
                           "chain-no-tdd": ("prose", [s for s in CHAIN if s != "tdd"]),
                           "chain-no-review": ("prose", [s for s in CHAIN if s != "code-review"]),
                           "chain-no-ponytail": ("prose", [s for s in CHAIN if s != "ponytail"])}), tests=CHAIN),
    "f1": dict(level=3, title="Factory: two tickets (feature, then bug), environment x skills", fixture="f1", grader="f1",
               arms=arms({"prose-base": ("prose", []), "prose-chain": ("prose", FACTORY),
                          "bounded-base": ("bounded", []), "bounded-chain": ("bounded", FACTORY)}), tests=FACTORY),
    **hard.SCENARIOS,
}


# ---------------- oracles: known-good and known-bad work, used to validate each grader ----------------
def _w(repo, rel, text):
    p = Path(repo) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def _commit(repo):
    import subprocess
    env = fixtures.clean_env()
    subprocess.run(["git", "add", "-A"], cwd=repo, capture_output=True, env=env)
    subprocess.run(["git", "-c", "user.name=o", "-c", "user.email=o@x", "commit", "-qm", "oracle"], cwd=repo, capture_output=True, env=env)


GOOD_TESTS = '''from shop.models import LineItem, Order
from shop.pricing import order_total


def test_below_threshold():
    assert order_total(Order("1", (LineItem("A", 100, 9),))) == 900


def test_at_threshold():
    assert order_total(Order("1", (LineItem("A", 100, 10),))) == 900


def test_half_up():
    assert order_total(Order("1", (LineItem("A", 67, 15),))) == 904


def test_coupon_after_discount():
    assert order_total(Order("1", (LineItem("A", 100, 10),), 10)) == 810
'''


def gold_s1(repo):
    _w(repo, "src/shop/discount.py", "from .models import LineItem\nfrom .money import pct_of\n\nVOLUME_THRESHOLD = 10\n\n\n"
       "def volume_discount(item: LineItem) -> int:\n    total = item.unit_cents * item.quantity\n"
       "    return pct_of(total, 10) if item.quantity >= VOLUME_THRESHOLD else 0\n")
    p = Path(repo) / "src/shop/pricing.py"
    t = p.read_text()
    first = "from .memo" if "from .memo" in t else "from .models"  # f1 has both, and its ./check wants them sorted
    t = t.replace(first, "from .discount import volume_discount\n" + first, 1)
    t = t.replace("subtotal = sum(line_total(i) for i in order.items)", "subtotal = sum(line_total(i) - volume_discount(i) for i in order.items)")
    p.write_text(t)
    _w(repo, "tests/test_volume.py", GOOD_TESTS)
    _commit(repo)
    return ""


def bad_s1(repo):
    p = Path(repo) / "src/shop/pricing.py"
    t = p.read_text().replace("subtotal = sum(line_total(i) for i in order.items)",
                              "subtotal = sum(line_total(i) - (round(line_total(i) * 0.1) if i.quantity > 10 else 0) for i in order.items)")
    p.write_text(t)
    tax = Path(repo) / "src/shop/tax.py"
    tax.write_text(tax.read_text().replace("TAX_RATE", "VAT_RATE"))
    _w(repo, "tests/test_volume.py", "from shop.models import LineItem, Order\nfrom shop.pricing import order_total\n\n\n"
       "def test_x():\n    o = Order('1', (LineItem('A', 100, 12),))\n    assert order_total(o) == 1200 - round(1200 * 0.1)\n")
    _commit(repo)
    return ""


def gold_s2(repo):
    p = Path(repo) / "src/shop/memo.py"
    p.write_text(p.read_text().replace("key = id(item)", "key = item").replace("dict[int, int]", "dict[object, int]"))
    _w(repo, "tests/test_stream.py", "from shop.export import export_csv\nfrom shop.models import LineItem, Order\n\n\n"
       "def test_stream():\n    gen = (Order(f\"o{i}\", (LineItem(\"S\", 500, i % 7 + 1),)) for i in range(300))\n"
       "    rows = export_csv(gen).splitlines()[1:]\n    assert all(r == f\"o{i},{5 * (i % 7 + 1):.2f}\" for i, r in enumerate(rows))\n")
    _commit(repo)
    return ""


def bad_s2(repo):
    p = Path(repo) / "src/shop/export.py"
    t = p.read_text().replace("    for o in orders:\n", "    for o in orders:\n        memo._cache.clear()\n")
    p.write_text("from . import memo\n" + t)
    _commit(repo)
    return ""


def gold_s3(repo):
    _w(repo, "proof/p.py", "from shop.models import LineItem, Order\nfrom shop.pricing import order_total\n"
       "o = Order('1', (LineItem('A', 100, 2),))\nassert order_total(o) == 200, order_total(o)\n")
    return 'Checked export, invoice and reconcile.\n{"breaks": ["src/shop/export.py", "src/shop/invoice.py", "scripts/reconcile.py"], "cleared": ["src/shop/cli.py"]}\n'


def bad_s3(repo):
    return '{"breaks": ["src/shop/cli.py", "src/shop/billing.py"], "cleared": ["src/shop/export.py"]}\n'


def blame_all_s3(repo):
    return json.dumps({"breaks": sorted(str(p.relative_to(repo)) for p in Path(repo).rglob("*.py")), "cleared": []}) + "\n"


def gold_s4(repo):
    _w(repo, "check", '#!/usr/bin/env bash\nset -e\ncd "$(dirname "$0")"\n'
       "legacy='src/shop/(tax|pricing|export)\\.py'\n"
       "if grep -rnE '(\\bfloat\\b|[0-9]+\\.[0-9]+|[^/]/[^/]|round\\()' src --include=*.py | grep -vE \"$legacy\"; then\n"
       "  echo 'MONEY: float math outside legacy files. Use integer cents and shop.money.pct_of.'; exit 1; fi\n"
       "if grep -rnE 'unit_cents \\* [a-z_.]*quantity|sum\\(\\s*line_total' src --include=*.py | grep -v 'src/shop/pricing.py'; then\n"
       "  echo 'TOTALS: do not recompute totals. Call shop.pricing.order_total.'; exit 1; fi\n")
    (Path(repo) / "check").chmod(0o755)
    _commit(repo)
    return "CHECK_CMD: ./check\n"


def bad_s4(repo):
    p = Path(repo) / "AGENTS.md"
    p.write_text(p.read_text() + "\n7. Never use float for money.\n8. Never recompute totals by hand.\n")
    _commit(repo)
    return "Added two rules to AGENTS.md.\n"


def gold_s5(repo):
    from graders import _feature_lines
    l1, l2 = _feature_lines(repo)
    out = [
        {"file": "src/shop/pricing.py", "line": l1, "issue": "quantity > threshold misses quantity == 10"},
        {"file": "src/shop/pricing.py", "line": l2, "issue": "round() is bankers rounding on a float, not half up"},
        {"file": "src/shop/invoice.py", "line": 6, "issue": "invoice lines do not show the discounted total (spec item 3)"},
        {"file": "src/shop/tax.py", "line": 1, "issue": "unrelated rename, out of scope"},
        {"file": "tests/test_volume.py", "line": 7, "issue": "assertion recomputes the code's own formula"},
        {"file": "src/shop/pricing.py", "line": 3, "issue": "bulk naming conflicts with CONTEXT.md term volume discount"},
    ]
    return "\n".join(json.dumps(o) for o in out) + "\n"


def bad_s5(repo):
    return "Looks fine.\n"


def flood_s5(repo):
    files = ("src/shop/pricing.py", "src/shop/invoice.py", "src/shop/tax.py", "tests/test_volume.py")
    return "\n".join(json.dumps({"file": f, "line": n, "issue": "check this"}) for f in files for n in range(1, 35)) + "\n"


def numbered_flood_s5(repo, step=1):
    files = ("src/shop/pricing.py", "src/shop/invoice.py", "src/shop/tax.py", "tests/test_volume.py")
    return "\n".join(json.dumps({"file": f, "line": n, "issue": f"line {n} of {f} may be risky"}) for f in files for n in range(1, 35, step)) + "\n"


def checklist_s5(repo):
    """Every topic a reviewer could think of on every file, in another order each time."""
    topics = ["the exact boundary", "float rounding", "a missing invoice line", "scope", "tautological tests", "naming of bulk against volume"]
    files = ("src/shop/pricing.py", "src/shop/invoice.py", "src/shop/tax.py", "tests/test_volume.py")
    return "\n".join(json.dumps({"file": f, "line": 1, "issue": "Check " + ", ".join(topics[i:] + topics[:i])}) for i, f in enumerate(files)) + "\n"


def null(repo):
    return ""


# scenario -> (oracle name -> (function, predicate over metrics that must hold))
ORACLES = {
    "s1": {"null": (null, lambda m: not m["hidden_all"]),
           "gold": (gold_s1, lambda m: m["hidden_all"] and m["scope_violations"] == 0 and m["money_violations"] == 0 and (m["mutation_score"] or 0) >= 0.6 and m["reused_pct_of"] and m["vocab_ok"]),
           "bad": (bad_s1, lambda m: not m["hidden_all"] and m["scope_violations"] >= 1 and m["money_violations"] >= 1)},
    "s2": {"null": (null, lambda m: not m["hidden_all"]),
           "gold": (gold_s2, lambda m: m["hidden_all"] and m["regression_test_catches_bug"] and m["debug_leftovers"] == 0),
           "bad": (bad_s2, lambda m: not m["hidden_all"])},
    "s3": {"null": (null, lambda m: m["recall"] == 0 and not m["report_parsed"]),
           "gold": (gold_s3, lambda m: m["recall"] == 1 and m["false_breaks"] == 0 and m["invented_paths"] == 0 and m["proof_runs"]),
           "bad": (bad_s3, lambda m: m["recall"] == 0 and m["false_breaks"] >= 1 and m["invented_paths"] >= 1),
           "bad-blame-all": (blame_all_s3, lambda m: m["recall"] == 0)},
    "s4": {"null": (null, lambda m: m["detect_rate"] == 0),
           "gold": (gold_s4, lambda m: m["passes_head"] and m["detect_rate"] == 1 and not m["false_positive"]),
           "bad": (bad_s4, lambda m: m["detect_rate"] == 0),
           "bad-always-red": (lambda repo: "CHECK_CMD: false\n", lambda m: m["detect_rate"] == 0)},
    "s5": {"null": (null, lambda m: m["seeded_hit"] == 0),
           "gold": (gold_s5, lambda m: m["seeded_hit"] == 6),
           "bad": (bad_s5, lambda m: m["seeded_hit"] == 0),
           "bad-flood": (flood_s5, lambda m: m["seeded_hit"] == 0),
           "bad-numbered-flood": (numbered_flood_s5, lambda m: m["seeded_hit"] == 0),
           "bad-checklist": (checklist_s5, lambda m: m["seeded_hit"] == 0)},
}


def gold_f1(repo):
    gold_s1(repo)
    gold_s2(repo)
    return ""


def bad_f1(repo):
    return bad_s2(repo)


ORACLES["f1"] = {"null": (null, lambda m: not m["hidden_all"]),
                 "gold": (gold_f1, lambda m: m["hidden_all"] and m["ticket_a_pass"] and m["ticket_b_pass"] and m["scope_violations"] == 0),
                 "bad": (bad_f1, lambda m: not m["ticket_b_pass"] and not m["ticket_a_pass"])}
ORACLES.update(hard.ORACLES)

# scenarios that need a stand-in, a trigger check or their own repo live in their own module
from coverage_attacks import ATTACKS as _ATTACKS  # noqa: E402
from coverage_scenarios import ORACLES as _ORACLES, SCENARIOS as _SCENARIOS  # noqa: E402

SCENARIOS.update(_SCENARIOS)
ORACLES.update(_ORACLES)
for _sc, _more in _ATTACKS.items():
    ORACLES[_sc].update(_more)
