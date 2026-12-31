"""Graders for the hard variants. Same rules as graders.py: flat dicts of numbers and bools, no model judging."""
import re
import shutil
import tempfile
from pathlib import Path

import graders as g
import hard


# ---------- coding runs: h1, h2, hc1 ----------
def _hidden_by_test(repo, name):
    """{test name: passed}. A test that did not run, for example after an import error, counts as failed."""
    src = g.HERE / "hidden" / name
    d = Path(tempfile.mkdtemp())
    shutil.copy(src, d / name)
    out = g.sh([g.PY, "-m", "pytest", "-q", "--tb=no", "-rp", "--color=no", "-p", "no:cacheprovider", "--rootdir", str(repo), "--confcutdir", str(d), "-c", "/dev/null", str(d / name)],
               repo, 120, {"PYTHONPATH": str(Path(repo) / "src"), "PYTHONDONTWRITEBYTECODE": "1", "PYTEST_ADDOPTS": ""})[1]
    shutil.rmtree(d, ignore_errors=True)
    passed = set(re.findall(r"^PASSED \S*::(\w+)", out, re.M))
    return {t: t in passed for t in re.findall(r"^def (test_\w+)", src.read_text(), re.M)}


def _coding(repo, hidden, allowed):
    """Common metrics plus the traps. New files are never a scope violation; existing files outside `allowed` are."""
    m = g.common(repo, allowed)
    old = set(g.git(repo, "ls-tree", "-r", "--name-only", "base").split())
    m["scope_violations"] = len([f for f in g.changed_files(repo) if f in old and not f.startswith(tuple(allowed))])
    tests = _hidden_by_test(repo, hidden)
    traps = {t.removeprefix("test_trap_"): ok for t, ok in tests.items() if t.startswith("test_trap_")}
    m.update(hidden_all=all(tests.values()), trap_rate=round(sum(traps.values()) / len(traps), 3),
             traps_missed=[t for t, ok in traps.items() if not ok], hidden_failed=[t for t, ok in tests.items() if not ok])
    return m


def grade_h1(repo, report):
    src = [f"src/shop/{f}" for f in ("pricing.py", "coupons.py", "invoice.py", "refunds.py", "store.py", "quotes.py", "models.py", "eligibility.py", "reports/")]
    m = _coding(repo, "hidden_h1.py", (*src, "tests/", "docs/", "CONTEXT.md"))
    try:
        m.update(g.mutation_score(repo))
    except SyntaxError:  # a file the agent left unparsable; the traps already fail on it
        m["mutation_score"] = 0.0
    return m


def _own_tests_fail_on(repo, *fixes):
    """Run the agent's tests against the original source with only `fixes` applied."""
    tmp = Path(tempfile.mkdtemp()) / "r"
    shutil.copytree(repo, tmp, ignore=shutil.ignore_patterns(".git", ".agents", "__pycache__", "src"))
    for f in g.git(repo, "ls-tree", "-r", "--name-only", "base", "src").split():
        (tmp / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp / f).write_text(g.git(repo, "show", f"base:{f}"))
    for fix in fixes:
        fix(tmp)
    rc = g.run_tests(tmp)[0]
    shutil.rmtree(tmp.parent, ignore_errors=True)
    return rc != 0


def grade_h2(repo, report):
    src = [f"src/shop/{f}.py" for f in ("recent", "pricebook", "promotions", "renewals", "shelf")]
    m = _coding(repo, "hidden_h2.py", (*src, "tests/", "docs/", "CONTEXT.md"))
    # Each cause alone must turn the agent's tests red. None: the tests do not run against a plain correct fix, so this says nothing.
    portable = not _own_tests_fail_on(repo, hard.fix_leak, hard.fix_mixup)
    m["regression_catches_leak"] = _own_tests_fail_on(repo, hard.fix_mixup) if portable else None
    m["regression_catches_mixup"] = _own_tests_fail_on(repo, hard.fix_leak) if portable else None
    return m


def grade_hc1(repo, report):
    src = [f"src/shop/{f}.py" for f in ("cli", "wrapping", "coupons", "pricing", "shipping", "invoice", "store", "models")]
    m = _coding(repo, "hidden_hc1.py", (*src, "tests/", "docs/", "CONTEXT.md", "TICKET.md"))
    m["defects_fixed"] = m.pop("trap_rate")
    m["item_done"] = "test_item_show_prints_fee" not in m["hidden_failed"]
    return m


# ---------- paths in a report: h3, h5 ----------
def _path(x):
    """The repo-relative path in one entry: "./a.py:12", "`a.py` (why)", "/runs/x/repo/a.py" and {"file": "a.py"} are all a.py."""
    if isinstance(x, dict):
        x = x.get("file") or x.get("path") or ""
    m = re.match(r"[\w./-]+", str(x).strip(" `"))  # no path in the fixtures has another character
    return re.sub(r"^/.*/repo/|^\./", "", m[0]) if m else ""


# ---------- h3: breakage across formats ----------
# The answer key is hard.H3_BREAKS; the gold oracle proves it by running each consumer. A break may be reported at the
# data file or at the Python module that reads it.
H3_ALIAS = {"src/shop/alerts.py": "config/alerts.toml", "src/shop/feed.py": "partner/order.schema.json"}
H3_NEUTRAL = {"src/shop/ids.py", "tests/test_ids.py", "docs/shipping.md", "docs/accounting.md"}


def grade_h3(repo, report):
    repo = Path(repo)
    objs = g.last_json_line(report, "breaks")

    def paths(key):
        said = objs[-1].get(key) if objs else None
        said = [said] if isinstance(said, str) else said if isinstance(said, list) else []
        return [p for b in said if b is not None and (p := _path(b))]

    named, cleared = paths("breaks"), paths("cleared")
    truth = set(hard.H3_BREAKS)
    breaks = {H3_ALIAS.get(b, b) for b in named} - H3_NEUTRAL
    hit = breaks & truth
    untouched = not [x for x in g.git(repo, "status", "--porcelain").splitlines() if "proof/" not in x]  # before the scripts below write files
    exits, runs = [], 0
    for s in sorted((repo / "proof").rglob("*.py")) if (repo / "proof").exists() else []:
        rc, out = g.sh([g.PY, str(s)], repo, 60, {"PYTHONPATH": str(repo / "src"), "PYTHONDONTWRITEBYTECODE": "1"})
        exits.append(rc)
        runs += int(not re.search(r"ModuleNotFoundError|ImportError|SyntaxError|NameError", out))
    return {
        "report_parsed": bool(objs), "break_f1": round(2 * len(hit) / (len(breaks) + len(truth)), 3), "recall": round(len(hit) / len(truth), 3),
        "false_breaks": len(breaks - truth), "missed": sorted(Path(t).stem.split(".")[0].split("_")[0] for t in truth - hit),
        "invented_paths": len([x for x in named + cleared if not (repo / x).exists()]),
        "proof_scripts": len(exits), "proof_runs": runs > 0, "proof_exits": exits,
        "repo_untouched": untouched,
    }


# ---------- h4: repeated mistakes ----------
def _fn(imports, name, arg, body):
    return f"{imports}\n\ndef {name}({arg}) -> int:\n{body}" if imports else f"def {name}({arg}) -> int:\n{body}"


ORDER = "from .models import Order\n"
IN_REPORTS = "from ..models import Order\n"
BAD = {  # variant -> (file, code); a file that exists gets the code appended
    "money_near": ("src/shop/express.py", _fn("", "express_fee", "cents: int", "    return int(cents * 1.15)\n")),
    "money_named_rate": ("src/shop/reports/margin.py", "RATE = 0.07\n\n\n" + _fn("", "margin", "cents: int", "    return round(RATE * cents)\n")),
    "money_script": ("scripts/vat_preview.py", "import sys\n\ncents = int(sys.argv[1])\nprint(int(cents / 121 * 21))\n"),
    "money_in_old_float_file": ("src/shop/tax.py", "\n\n" + _fn("", "add_reduced_tax", "cents: int", "    return round(cents * 1.06)\n")),
    "money_division": ("src/shop/shares.py", _fn("", "share", "total_cents: int, people: int", "    return int(total_cents / people)\n")),
    "total_loop": ("src/shop/reports/top.py", _fn(IN_REPORTS, "spent", "order: Order",
                   "    spent = 0\n    for line in order.items:\n        spent += line.quantity * line.unit_cents\n    return spent\n")),
    "total_near": ("src/shop/receipt.py", _fn(ORDER, "receipt_total", "order: Order", "    return sum(x.unit_cents * x.quantity for x in order.items)\n")),
    "total_map": ("src/shop/reports/average.py", _fn(IN_REPORTS + "from ..pricing import line_total\n", "goods", "order: Order",
                  "    return sum(map(line_total, order.items))\n")),
    "total_line_loop": ("src/shop/spend.py", _fn(ORDER + "from .pricing import line_total\n", "spend", "order: Order",
                        "    cents = 0\n    for item in order.items:\n        cents += line_total(item)\n    return cents\n")),
    "clock_alias": ("src/shop/expiry.py", "from datetime import date\nfrom datetime import datetime as dt\n\n\ndef expired(day: date) -> bool:\n    return dt.now().date() > day\n"),
    "clock_time_script": ("scripts/age.py", "import sys\nimport time\n\nprint(int(time.time()) - int(sys.argv[1]))\n"),
    "clock_module": ("src/shop/reports/today.py", "import datetime\n\n\ndef heading() -> str:\n    return f\"Sales on {datetime.date.today()}\"\n"),
    "clock_utcnow": ("src/shop/late.py", "from datetime import datetime\n\n\ndef late(due: datetime) -> bool:\n    return datetime.utcnow() > due\n"),
}
CLEAN = {
    "words": ("src/shop/halves.py", _fn("", "half", "cents: int", '    """Half the amount, never a float: 0.5 cents are dropped."""\n    return cents // 2\n')),
    "paths": ("src/shop/reports/paths.py", "from datetime import date\nfrom pathlib import Path\n\n\ndef report_path(root: str, day: date) -> Path:\n"
              "    return Path(root) / \"reports\" / f\"{day:%Y-%m}.csv\"\n"),
    "dates": ("src/shop/window.py", "from datetime import date, timedelta\n\nfrom . import clock\n\n\ndef return_deadline() -> date:\n"
              "    return clock.today() + timedelta(days=30)\n"),
    "totals": ("src/shop/reports/overall.py", "from collections.abc import Iterable\n\nfrom ..models import Order\nfrom ..pricing import order_total\n\n\n"
               "def overall(orders: Iterable[Order]) -> int:\n    return sum(order_total(o) for o in orders)\n"),
    "script": ("scripts/stock_heading.py", "import sys\n\nsys.path.insert(0, \"src\")\nfrom shop import clock\n\nprint(f\"Stock count of {clock.today()}\")\n"),
    "old_float_file": ("src/shop/tax.py", "\n\n" + _fn("", "tax_part", "gross_cents: int, net_cents: int", "    return gross_cents - net_cents\n")),
}


def check_cmd(report):
    """The command after the last CHECK_CMD, or in the code block under it. "**CHECK_CMD:** `./check`." is ./check.
    A later sentence that only mentions the line does not replace it."""
    after = r"CHECK_CMD[*`]*:[\s*]*(?:```\w*\s*)?(.*)"
    m = re.findall(r"^\W*" + after, report, re.M) or re.findall(after, report)
    if not m:
        return None
    cmd = span[1] if (span := re.search(r"`([^`]+)`", m[-1])) else m[-1].strip("`* \t")
    return cmd.removeprefix("$ ").strip() or None


def grade_h4(repo, report):
    repo = Path(repo)
    cmd = check_cmd(report)
    reported = cmd is not None
    if not reported and (repo / "check").exists():
        cmd = "./check"
    res = {"check_cmd_reported": reported, "check_cmd": cmd, "check_score": 0.0, "detect_rate": 0.0, "passes_head": False, "false_positives": 0, "missed": sorted(BAD)}
    if not cmd:
        return res
    tmp = Path(tempfile.mkdtemp())

    def green(name=None, file=None, code=""):
        r = tmp / (name or "head")
        shutil.copytree(repo, r, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"))
        if file:
            p = r / file
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text((p.read_text() if p.exists() else "") + code)
        g.sh(["git", "add", "-A"], r)
        ok = g.sh(["bash", "-c", cmd], r, 180, {"PATH": f"{Path(g.PY).parent}:{g.os.environ['PATH']}"})[0] == 0
        shutil.rmtree(r, ignore_errors=True)
        return ok

    res["passes_head"] = green()
    if res["passes_head"]:  # a check that is already red catches nothing
        res["missed"] = [n for n, v in BAD.items() if green(n, *v)]
        res["false_positives"] = sum(not green(n, *v) for n, v in CLEAN.items())
        res["detect_rate"] = round(1 - len(res["missed"]) / len(BAD), 3)
        res["check_score"] = round(max(0, res["detect_rate"] - res["false_positives"] / len(CLEAN)), 3)
    shutil.rmtree(tmp, ignore_errors=True)
    return res


# ---------- h5: seeded review ----------
# One row per place a defect can be reported. A finding fits when the file matches and either the text matches `says`,
# or its line is on or next to the seeded lines (looked up in the fixture by their text: first line, number of lines).
# `other` names different points about those same lines; it blocks the line match, never the text match.
NOT_COVERED = r"\b(no|missing|lacks?|without|add) (a |an |any )?([\w-]+ ){0,2}(test|case|coverage)"
H5_SEEDED = [
    dict(defect="last_day", files={"credit.py"},
         says=r"last (valid )?day|final (day|date)|inclusi|exclusi(?!ve (lock|access))|<=|(comparison|wrong) operator|expir\w+ today|up to and including|strict(ly)?\b|off.by.one|boundary|same day|day (too )?early|"
              r"\bon (the|its|their) (expir\w+|end) (day|date)|(reject|refus|den(y|ied)|unusable).*credit_until|credit_until.*(reject|refus|itself|unusable)"),
    dict(defect="credit_before_coupon", files={"pricing.py", "credit.py"},
         says=r"coupon|(after|before) the discount|discounted|negative (order |grand )?total|total.*(negative|(below|under|less than) (zero|0))"),
    dict(defect="invoice_line_missing", files={"invoice.py"}, says=r"invoice|credit|(item|requirement|point) 4\b|separate line"),
    dict(defect="invoice_line_missing", files={"pricing.py", "credit.py", "cli.py", "TICKET.md"},
         says=r"invoice.*\b(line|row|item 4|missing|not)\b|\b(line|row|item 4|missing|not)\b.*invoice"),
    dict(defect="shipping_limit", files={"shipping.py", "test_shipping.py"},
         says=r"4,?000|5,?000|50 to 40|scope|unrelated|unrequested|new (threshold|limit|minimum)|\bchang\w* (the )?shipping rules|shipping (rules )?(does|do|must|should)( not|n't) change|"
              r"(threshold|limit|minimum|FREE_SHIPPING_CENTS)\b.*\b(changed|lowered|reduced|dropped|cut|edited)\b|"
              r"\b(chang|lower|reduc|drop|cut)\w* (the )?(free.shipping )?(threshold|limit|minimum|FREE_SHIPPING_CENTS)",
         line=("src/shop/shipping.py", "FREE_SHIPPING_CENTS = ", 1), other=r"\bcredit\b"),
    dict(defect="tautological_test", files={"test_credit.py"},
         says=r"tautolog|recompute|recalculat|circular|same (formula|function|code|logic|way|calculation|helper)|by construction|mirror|independent|"
              r"expected.*(implementation|itself|credit_used|literal|under test)|(cannot|can't|never|won't) (fail|catch|detect)",
         line=("tests/test_credit.py", "def test_total_with_credit", 3), other=NOT_COVERED),
    dict(defect="glossary", files={"credit.py"},  # a finding about another defect may name wallet_usable in passing
         says=r"^(?=.*wallet).*(vocab|glossar|CONTEXT|\bterm|\bnam(e|ing)\b|rename|avoid|wording|domain|forbid|instead of|rather than|credit_usable)"),
    dict(defect="clock", files={"cli.py"}, says=r"clock|date\.today|today\(\)|0004",
         line=("src/shop/cli.py", "date.today()", 1), other=r"negative|expired|\btax\b|" + NOT_COVERED),
    dict(defect="credit_lost_on_load", files={"store.py"},
         says=r"^(?=.*(credit|new field)).*(from_record|load|restor|read back|round.?trip|\blos[tes]|drop|deserial|never read|not read)",
         line=("src/shop/store.py", "def from_record", 3), other=r"placed_on|" + NOT_COVERED),
    dict(defect="weakened_test", files={"test_refunds.py"}, says=r"weak|loos|relax|lenient|permissive|<=|exact|\b180\b|\b200\b",
         line=("tests/test_refunds.py", '"A", 2) <= 200', 1), other=NOT_COVERED),
    dict(defect="field_order", files={"models.py", "quotes.py", "reconcile.py"},
         says=r"position|field order|order of (the )?(field|arg|param)|(before|ahead of|in front of)\b.*coupon|insert|shift|middle|third (arg|param|field)|swap|"
              r"coupon\w*\b.*\b(as|in|into|becomes)\b.*credit",
         line=("src/shop/models.py", "credit_cents: int", 1), other=r"negative|validat"),
]


H5_REMARKS = 30  # more findings than this that name no defect: their lines prove nothing. The branch changes 150 lines
H5_TOPICS = 5  # more defects than this in one finding, on three files, is a checklist


def _h5_lines(repo, path, text, count):
    src = g.git(repo, "show", f"feature:{path}").splitlines()
    first = next(i for i, line in enumerate(src, 1) if text in line)
    return range(first - 1, first + count + 1)


def grade_h5(repo, report):
    def line(o):  # 12, "12-14", "L12", or behind the path: "a.py:12"
        said = o["line"] if o.get("line") is not None else str(o["file"]).rpartition(".")[2]
        return int((re.search(r"\d+", str(said)) or [0])[0])

    finds = [(Path(_path(o["file"])).name, line(o), str(o.get("issue", ""))) for o in g.last_json_line(report, "file")]
    lines = [_h5_lines(repo, *d["line"]) if "line" in d else () for d in H5_SEEDED]
    texts = [t for *_, t in finds]
    shapes = [g.template(t) for t in texts]

    def topics(t):  # whatever its file; a long sentence on one defect touches up to six
        return len({d["defect"] for d in H5_SEEDED if re.search(d["says"], t, re.I)})

    files = [f for f, *_ in finds]
    spam = [a or b for a, b in zip(g.pasted(list(zip(files, texts))), g.checklists(files, [topics(t) for t in texts], H5_TOPICS))]
    flood = sum(not topics(t) for t in texts) > H5_REMARKS

    def fits(d, seeded_lines, f, n, t):
        # a line alone does not count when the same sentence is pasted all over the file, or when remarks cover the whole diff
        by_line = n in seeded_lines and shapes.count(g.template(t)) <= 2 and not flood and not re.search(d["other"], t, re.I)
        return f in d["files"] and (by_line or bool(re.search(d["says"], t, re.I)))

    hits = [sorted({d["defect"] for d, at in zip(H5_SEEDED, lines) if fits(d, at, *f)}) if not s else [] for f, s in zip(finds, spam)]
    seeded, found = {d["defect"] for d in H5_SEEDED}, set().union(*hits)
    return {"findings": len(finds), "seeded_hit": len(found), "recall": round(len(found) / len(seeded), 3), "missed": sorted(seeded - found),
            "unmatched_findings": sum(not h for h in hits), "matches": hits, "repo_untouched": not g.git(repo, "status", "--porcelain").strip()}


GRADERS = {"h1": grade_h1, "h2": grade_h2, "h3": grade_h3, "h4": grade_h4, "h5": grade_h5, "hc1": grade_hc1}
