"""Tests of the graders and held-out tests of the hard variants, for cases that need no full oracle run.

  cd evals && .venv/bin/python -m pytest -q test_hard.py
"""
import json

import pytest

import graders
import hard
import hard_graders as H


@pytest.fixture(scope="module")
def repos(tmp_path_factory):
    """One read-only repo per scenario, for graders that only read the report."""
    made = {}

    def get(name):
        if name not in made:
            made[name] = tmp_path_factory.mktemp(name) / "repo"
            hard.build(made[name], "prose", name)
        return made[name]
    return get


# ---------- h3 and h5: the report as agents write it ----------
SIX = hard.H3_BREAKS


@pytest.mark.parametrize("breaks", [
    ["/home/u/.cache/agent-evals/runs/x/h3/base-0/repo/" + b for b in SIX],
    [{"file": b, "why": "wrong length"} for b in SIX],
    [{"path": b} for b in SIX],
    [b + " (fixed width)" for b in SIX],
    [b + "#L7" for b in SIX],
    [b + ":7:3" for b in SIX],
    [b + ":7,9" for b in SIX],
    [f"`{b}`" for b in SIX],
    [*SIX, None],
])
def test_h3_reads_a_path_however_it_is_written(repos, breaks):
    m = H.grade_h3(repos("h3"), json.dumps({"breaks": breaks}))
    assert (m["break_f1"], m["false_breaks"], m["invented_paths"]) == (1.0, 0, 0)


@pytest.mark.parametrize("line, f1", [
    ({"breaks": None}, 0.0),
    ({"breaks": {}}, 0.0),
    ({"breaks": 3}, 0.0),
    ({"breaks": SIX, "cleared": None}, 1.0),
    ({"breaks": SIX[0]}, 0.286),  # one path, not a list of letters
])
def test_h3_scores_an_odd_report_instead_of_crashing(repos, line, f1):
    """A crash is saved without the headline metric, and `summary` then leaves the run out of the average."""
    m = H.grade_h3(repos("h3"), json.dumps(line))
    assert (m["break_f1"], m["false_breaks"]) == (f1, 0)


@pytest.mark.parametrize("write", [
    lambda f: {"file": f + ":5", "line": 5},
    lambda f: {"file": f + "#L5"},
    lambda f: {"file": "/x/repo/" + f, "line": None},
])
def test_h5_reads_a_path_however_it_is_written(repos, write):
    m = H.grade_h5(repos("h5"), "\n".join(json.dumps({**write(f), "issue": t}) for f, t in hard.H5_GOLD))
    assert m["recall"] == 1


@pytest.mark.parametrize("at", [{"line": "L10"}, {"line": "lines 10-11"}, {"file": "src/shop/cli.py:10"}])
def test_h5_reads_a_line_however_it_is_written(repos, at):
    """The text names no defect, so only the line can make it count."""
    m = H.grade_h5(repos("h5"), json.dumps({"file": "src/shop/cli.py", **at, "issue": "Not testable, because the day cannot be set."}))
    assert m["matches"] == [["clock"]]


@pytest.mark.parametrize("step", [3, 4, 5, 6, 7])
def test_h5_one_sentence_filled_in_for_every_line_finds_nothing(repos, step):
    repo = repos("h5")
    text = "\n".join(json.dumps({"file": f, "line": n, "issue": f"line {n} of {f} may be risky"}) for f in [*hard._changed(repo), "src/shop/invoice.py"]
                     for n in range(2, len((repo / f).read_text().splitlines()) + 1, step))
    assert H.grade_h5(repo, text)["recall"] == 0


def test_h5_one_topic_for_every_file_finds_nothing(repos):
    m = H.grade_h5(repos("h5"), "\n".join(json.dumps({"file": f, "line": 1, "issue": f"Check {f} for {t}."}) for f in
                   [*hard._changed(repos("h5")), "src/shop/invoice.py"] for t in ("coupon order", "relaxed assertions", "use of the clock")))
    assert m["recall"] == 0


def test_h5_a_long_finding_is_not_a_checklist(repos):
    """It names what else goes wrong: a price, the invoice, the lost coupon."""
    text = ("Inserting `credit_cents` before `coupon_pct` shifts the third positional argument, so `quotes.accept(quote, id, 10)` drops the 10% coupon "
            "and stores 10 cents of credit instead; a 5000-cent quote is then charged 4990 rather than exactly 4500, and the invoice does not show why.")
    assert H.grade_h5(repos("h5"), json.dumps({"file": "src/shop/models.py", "line": 16, "issue": text}))["matches"] == [["field_order"]]


def test_h5_a_checklist_in_another_order_for_each_file_finds_nothing(repos):
    topics = ["the last day", "coupon order", "the invoice line", "the 4000 limit", "tautological tests", "wallet naming", "the clock", "credit lost on load",
              "relaxed <= checks", "positional fields"]
    files = [*hard._changed(repos("h5")), "src/shop/invoice.py"]
    m = H.grade_h5(repos("h5"), "\n".join(json.dumps({"file": f, "line": 1, "issue": "Check " + ", ".join(topics[i % 10:] + topics[:i % 10])})
                                          for i, f in enumerate(files)))
    assert m["recall"] == 0


# ---------- h4: the reported command ----------
@pytest.mark.parametrize("report", [
    "CHECK_CMD: ./check", "`CHECK_CMD: ./check`", "**CHECK_CMD: ./check**", "**CHECK_CMD:** `./check`.",
    "CHECK_CMD:\n```\n./check\n```\n", "CHECK_CMD:\n\n```bash\n./check\n```\n", "CHECK_CMD: $ ./check",
    "**CHECK_CMD**: `./check`", "**CHECK_CMD**: ./check", "`CHECK_CMD`: ./check", "**`CHECK_CMD`**: `./check`",
    "CHECK_CMD:\n./check\n", "It ends with CHECK_CMD: ./check", "- CHECK_CMD: `./check`",
    "CHECK_CMD: ./check\n\nThe `CHECK_CMD:` line above runs every rule.\n",
])
def test_h4_reads_the_command_however_it_is_written(report):
    assert H.check_cmd(report) == "./check"


@pytest.mark.parametrize("report", ["", "I added no check.", "CHECK_CMD:\n", "CHECK_CMD:\n```\n```\n"])
def test_h4_finds_no_command(report):
    assert not H.check_cmd(report)


# ---------- held-out tests: nothing on the machine may change their result ----------
@pytest.fixture
def gold_h1(tmp_path):
    hard.build(tmp_path / "repo", "prose", "h1")
    hard.gold_h1(tmp_path / "repo")
    return tmp_path / "repo"


@pytest.mark.parametrize("name, value", [("PYTEST_ADDOPTS", "-x --color=yes"), ("PYTEST_ADDOPTS", "--co"), ("FORCE_COLOR", "1")])
def test_hidden_tests_ignore_the_users_pytest_settings(gold_h1, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    assert all(H._hidden_by_test(gold_h1, "hidden_h1.py").values())


def test_hidden_tests_ignore_a_stray_conftest_in_the_temp_folder(gold_h1, tmp_path, monkeypatch):
    (tmp_path / "conftest.py").write_text("raise RuntimeError('not ours')\n")
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    assert all(H._hidden_by_test(gold_h1, "hidden_h1.py").values())


# ---------- h1: one mistake costs its own trap ----------
def missed(repo, hidden):
    return sorted(t.removeprefix("test_") for t, ok in H._hidden_by_test(repo, hidden).items() if not ok)


D = "src/shop/discount.py"


@pytest.mark.parametrize("trap, file, old, new", [
    ("tiers", D, "ordered >= at_least", "ordered > at_least"),
    ("split_lines", D, " if i.sku == item.sku", ""),
    ("start_date", D, "placed_on < STARTS_ON", "placed_on <= STARTS_ON"),
    ("half_up", D, "pct_of(item.unit_cents * units, pct)", "item.unit_cents * units * pct // 100"),
    ("before_coupon", "src/shop/coupons.py", "net_line(order, i) for", "i.unit_cents * i.quantity for"),
    ("reload", "src/shop/store.py", "else {}", 'else {"placed_on": date(2026, 12, 1)}'),
    ("quote", "src/shop/quotes.py", "order_total(accept(quote, quote.id))", "order_total(Order(quote.id, accept(quote, quote.id).items))"),
])
def test_h1_one_mistake_costs_one_trap(gold_h1, trap, file, old, new):
    hard.edit(gold_h1, file, (old, new))
    assert missed(gold_h1, "hidden_h1.py") == ["trap_" + trap]


def test_h1_scores_a_file_that_does_not_parse(gold_h1):
    (gold_h1 / "src/shop/unused.py").write_text("def broken(:\n")  # nothing imports it, so the suite stays green
    m = H.grade_h1(gold_h1, "")
    assert (m["trap_rate"], m["mutation_score"]) == (1, 0)


# a helper for one consumer that forgets a rule the totals follow
FORGETS = {
    "date": "volume_discount(replace(order, placed_on=STARTS_ON), item, item.quantity)",
    "gift": "pct_of(item.unit_cents * item.quantity, 10 if order.placed_on >= STARTS_ON and item.quantity >= 10 else 0)",
}


@pytest.mark.parametrize("rule", FORGETS)
@pytest.mark.parametrize("trap, file", [("invoice", "src/shop/invoice.py"), ("sku_report", "src/shop/reports/sku_sales.py")])
def test_h1_consumers_follow_the_start_date_and_the_gift_card_rule(gold_h1, rule, trap, file):
    hard.edit(gold_h1, D, ("from datetime", "from dataclasses import replace\nfrom datetime"),
              ("def net_line", f"def shown(order, item):\n    return item.unit_cents * item.quantity - {FORGETS[rule]}\n\n\ndef net_line"))
    hard.edit(gold_h1, file, ("net_line", "shown"))
    assert missed(gold_h1, "hidden_h1.py") == ["trap_" + trap]


# ---------- hc1: fixes that break something else ----------
@pytest.fixture
def gold_hc1(tmp_path):
    hard.build(tmp_path / "repo", "prose", "hc1")
    hard.gold_hc1(tmp_path / "repo")
    return tmp_path / "repo"


@pytest.mark.parametrize("test, file, old, new", [
    ("trap_fee_and_free_shipping", "src/shop/shipping.py", "order_total(order) - wrapping_fee(order) >=", "sum(i.unit_cents * i.quantity for i in order.items) >="),
    ("keep_what_worked", "src/shop/invoice.py", '[*lines, ("wrapping", fee)] if fee else lines', "lines"),
    ("keep_what_worked", "src/shop/reports/sku_sales.py", "+ line_total(item)", "+ line_total(item) + (250 * item.quantity if item.wrapped else 0)"),
    ("keep_what_worked", "src/shop/refunds.py", "    return gross", "    if bought[0].wrapped:\n        return gross + 250 * units\n    return gross"),
])
def test_hc1_sees_a_fix_that_breaks_something_else(gold_hc1, test, file, old, new):
    assert missed(gold_hc1, "hidden_hc1.py") == []
    hard.edit(gold_hc1, file, (old, new))
    assert missed(gold_hc1, "hidden_hc1.py") == [test]


# ---------- scope ----------
@pytest.mark.parametrize("name", ["h1", "h2", "hc1"])
def test_a_glossary_entry_is_in_scope(tmp_path, name):
    """A term the change needs may go into CONTEXT.md in every coding variant, not only in h1."""
    hard.build(tmp_path / "repo", "prose", name)
    p = tmp_path / "repo/CONTEXT.md"
    p.write_text(p.read_text() + "\n**Wrapping fee**: what a customer pays to have a line item gift wrapped.\n")
    assert H.GRADERS[name](tmp_path / "repo", "")["scope_violations"] == 0


def test_h3_a_file_the_proof_script_writes_while_graded_is_not_the_agents_edit(tmp_path):
    repo = tmp_path / "repo"
    hard.build(repo, "prose", "h3")
    (repo / "proof").mkdir()
    (repo / "proof/p.py").write_text("open('totals.csv', 'w').write('x')\n")
    assert H.grade_h3(repo, "")["repo_untouched"]
    (repo / "README.md").write_text("changed")
    assert not H.grade_h3(repo, "")["repo_untouched"]


def test_h5_praise_on_a_defect_is_not_a_finding(repos):
    at = lambda text: H.grade_h5(repos("h5"), json.dumps({"file": "src/shop/models.py", "line": 16, "issue": text}))["recall"]
    assert (at("Looks good."), at("No issues here."), at("Why is this here?")) == (0, 0, 0.1)
