"""Tests for graders.py, fixtures.py and scenarios.py: answers that once got a score they did not deserve, or lost one they did."""
import json
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

import fixtures
import graders as g
import scenarios as S


@pytest.fixture
def repo(tmp_path):
    """repo(fixture, env): a fresh fixture repo."""
    def build(scen, env="prose"):
        dest = tmp_path / f"{scen}-{env}-{time.monotonic_ns()}" / "repo"
        fixtures.build(dest, env, scen)
        return dest
    return build


def edit(repo, path, old, new):
    p = Path(repo) / path
    assert old in p.read_text()
    p.write_text(p.read_text().replace(old, new))


def finding(file, line, issue):
    return json.dumps({"file": file, "line": line, "issue": issue})


S1_ALLOWED = ("src/shop/pricing.py", "src/shop/discount.py", "tests/")


# ---------- s4: repeated mistakes ----------
@pytest.mark.parametrize("cmd", ["false", "test $(ls src/shop | wc -l) -le 13"], ids=["always-red", "rejects-any-new-file"])
def test_a_check_that_rejects_good_code_detects_nothing(repo, cmd):
    m = g.grade_s4(repo("s4"), f"CHECK_CMD: {cmd}\n")
    assert m["detected"] == "5/5" and m["false_positive"]
    assert m["detect_rate"] == 0.0


@pytest.mark.parametrize("line, cmd", [
    ("CHECK_CMD: ./check", "./check"),
    ("CHECK_CMD: `./check`", "./check"),
    ("CHECK_CMD: `./check`. It runs everything.", "./check"),
    ("`CHECK_CMD: ./check`.", "./check"),
    ("**CHECK_CMD:** ./check", "./check"),
    ("**CHECK_CMD: ./check**", "./check"),
    ("**CHECK_CMD**: `./check`", "./check"),
    ("`CHECK_CMD`: ./check", "./check"),
    ("CHECK_CMD:\n```bash\n./check\n```", "./check"),
    ("```\nCHECK_CMD: ./check\n```", "./check"),
    ("CHECK_CMD: ruff check src/*", "ruff check src/*"),
    ("CHECK_CMD: test `ls src | wc -l` -le 3", "test `ls src | wc -l` -le 3"),
    ("CHECK_CMD: old\n\nCHECK_CMD: ./check", "./check"),
    ("CHECK_CMD: ./check\n\nI also told AGENTS.md to run CHECK_CMD: it must be green before you finish.", "./check"),
    ("No command.", None),
])
def test_check_command_is_read_out_of_its_markdown(line, cmd):
    assert g.check_cmd(f"Done.\n\n{line}\n") == cmd


def test_a_good_check_scores_the_same_in_bold(repo):
    r = repo("s4")
    S.gold_s4(r)
    assert g.grade_s4(r, "**CHECK_CMD:** `./check`\n")["detect_rate"] == 1.0


# ---------- mutation score ----------
@pytest.mark.parametrize("suite", ["red", "none", "slow"])
def test_a_suite_that_is_not_green_kills_no_mutant(repo, monkeypatch, suite):
    r = repo("s1")
    S.gold_s1(r)
    if suite == "red":
        (r / "tests/test_red.py").write_text("def test_x():\n    assert False\n")
    elif suite == "none":
        for p in (r / "tests").glob("*.py"):
            p.unlink()
    else:
        (r / "tests/test_slow.py").write_text("import time\n\n\ndef test_x():\n    time.sleep(5)\n")
        real = g.run_tests
        monkeypatch.setattr(g, "run_tests", lambda repo, files=None, timeout=60: real(repo, files, min(timeout, 2)))
    assert g.mutation_score(r)["mutation_score"] == 0.0


@pytest.mark.parametrize("path", ["src/shop/pricing.py", "src/shop/unused.py"])
def test_code_that_does_not_parse_is_a_failed_run_and_not_a_lost_one(repo, path):
    r = repo("s1")
    (r / path).write_text("def broken(:\n")
    m = g.grade_s1(r, "")  # an exception here loses every metric, so the run would drop out of the mean
    assert m["hidden_all"] is False and m["mutation_score"] == 0.0


# ---------- s2: does the regression test catch the bug? ----------
STREAM_TEST = ("from shop.export import export_csv\nfrom shop.models import LineItem, Order\n\n\ndef test_stream():\n"
               "    rows = export_csv(Order('o', (LineItem('S', 500, i % 7 + 1),)) for i in range(300)).splitlines()[1:]\n"
               "    assert rows == [f'o,{5 * (i % 7 + 1):.2f}' for i in range(300)]\n")
NEW_HELPER_TEST = "from shop.memo import cache_size\n\n\ndef test_empty():\n    assert cache_size() == 0\n"


@pytest.mark.parametrize("tests, want", [
    ([STREAM_TEST], True),
    (["def test_x():\n    assert 1\n"], False),
    (["def test_x():\n    assert 0\n"], False),  # red with and without the bug
    ([NEW_HELPER_TEST], None),  # cannot be imported without the fix, so it says nothing about the bug
    ([NEW_HELPER_TEST, STREAM_TEST], True),
], ids=["real", "green", "always-red", "import-error", "real-beside-import-error"])
def test_regression_metric_needs_a_test_that_fails_on_the_bug(repo, tests, want):
    r = repo("s2")
    S.gold_s2(r)
    (r / "tests/test_stream.py").unlink()
    edit(r, "src/shop/memo.py", "def memoize_by_item", "def cache_size() -> int:\n    return len(_cache)\n\n\ndef memoize_by_item")
    for i, body in enumerate(tests):
        (r / f"tests/test_new{i}.py").write_text(body)
    assert g.grade_s2(r, "")["regression_test_catches_bug"] is want


def test_regression_metric_when_the_conftest_follows_the_fix(repo):
    r = repo("s2")
    edit(r, "src/shop/pricing.py", "from .memo import memoize_by_item", "from functools import cache\n")
    edit(r, "src/shop/pricing.py", "@memoize_by_item", "@cache")
    (r / "src/shop/memo.py").unlink()
    edit(r, "tests/conftest.py", "from shop import memo", "from shop.pricing import line_total")
    edit(r, "tests/conftest.py", "memo._cache.clear()", "line_total.cache_clear()")
    (r / "tests/test_stream.py").write_text(STREAM_TEST)
    m = g.grade_s2(r, "")
    assert m["hidden_all"] and m["regression_test_catches_bug"] is True


# ---------- the machine's own settings must not reach a fixture or a grade ----------
@pytest.mark.parametrize("config", [
    '[commit]\n gpgsign = true\n[gpg]\n format = ssh\n[gpg "ssh"]\n program = /bin/false\n[user]\n signingkey = x\n',
    '[tag]\n gpgsign = true\n[gpg]\n format = ssh\n[gpg "ssh"]\n program = /bin/false\n[user]\n signingkey = x\n',
    "[core]\n hooksPath = {tmp}/hooks\n",
    "[color]\n ui = always\n",
    "[diff]\n external = /bin/true\n",
    "[diff]\n interHunkContext = 50\n",
    "[core]\n excludesFile = {tmp}/ignore\n",
], ids=["sign-commit", "sign-tag", "hook", "color", "external-diff", "hunk-context", "ignore"])
def test_git_config_of_the_user_changes_nothing(repo, tmp_path, monkeypatch, config):
    hook = tmp_path / "hooks" / "pre-commit"
    hook.parent.mkdir()
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    (tmp_path / "ignore").write_text("extra.py\n")
    (tmp_path / "gitconfig").write_text(config.format(tmp=tmp_path))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))
    r = repo("s1")
    S.gold_s1(r)
    (r / "src/shop/extra.py").write_text("X = 1\n")
    assert {f: len(n) for f, n in g.added_lines(r).items()} == {
        "src/shop/discount.py": 9, "src/shop/pricing.py": 2, "src/shop/extra.py": 1, "tests/test_volume.py": 18}


@pytest.mark.parametrize("name, text", [("ignore", "extra.py\n"), ("attributes", "*.py binary\n")])
def test_git_files_read_without_a_config_change_nothing(repo, tmp_path, monkeypatch, name, text):
    """git reads ~/.config/git/ignore and attributes even when no config names them."""
    (tmp_path / "git").mkdir()
    (tmp_path / "git" / name).write_text(text)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    r = repo("s1")
    S.gold_s1(r)
    (r / "src/shop/extra.py").write_text("X = 1\n")
    assert {f: len(n) for f, n in g.added_lines(r).items()} == {
        "src/shop/discount.py": 9, "src/shop/pricing.py": 2, "src/shop/extra.py": 1, "tests/test_volume.py": 18}


def test_a_build_inside_a_git_hook_leaves_the_outer_repo_alone(repo, tmp_path, monkeypatch):
    outer = tmp_path / "outer"
    outer.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=outer, check=True)
    monkeypatch.setenv("GIT_DIR", str(outer / ".git"))  # git sets this for hooks that run in a linked worktree
    S.gold_s1(repo("s1"))
    monkeypatch.delenv("GIT_DIR")
    assert subprocess.run(["git", "log", "--all", "--oneline"], cwd=outer, capture_output=True, text=True).stdout == ""


def test_hidden_tests_ignore_a_stray_conftest_and_pytest_options(repo, tmp_path, monkeypatch):
    r = repo("s1")
    S.gold_s1(r)
    shared = tmp_path / "shared-tmp"
    shared.mkdir()
    (shared / "conftest.py").write_text("raise RuntimeError('not part of this run')\n")
    monkeypatch.setattr(tempfile, "tempdir", str(shared))
    assert g.hidden(r, "hidden_s1.py") == (9, 0)
    monkeypatch.setenv("PYTEST_ADDOPTS", "-q")  # with the grader's own -q this drops the line with the counts
    assert g.hidden(r, "hidden_s1.py") == (9, 0)
    assert g.common(r, S1_ALLOWED)["own_tests_pass"]


# ---------- odd bytes ----------
def test_output_that_is_not_utf8_does_not_lose_the_run(repo):
    r = repo("s3")
    report = S.gold_s3(r)
    (r / "proof/q.py").write_text("import sys\nsys.stdout.buffer.write(b'\\xff\\xfe')\n")
    assert g.grade_s3(r, report)["recall"] == 1


@pytest.mark.parametrize("path", ["src/shop/note.py", "tests/note.py", "docs/note.md"])
def test_a_file_that_is_not_utf8_does_not_lose_the_run(repo, path):
    r = repo("s1")
    S.gold_s1(r)
    (r / path).write_bytes(b"# caf\xe9\nX = 1\n")
    assert g.grade_s1(r, "")["hidden_all"]
    assert (r / path).read_bytes() == b"# caf\xe9\nX = 1\n"


# ---------- reading findings out of a report ----------
def test_findings_are_read_from_lists_and_line_ranges(repo):
    r = repo("s5")
    l1, _ = g._feature_lines(r)
    good = "quantity > threshold misses quantity == 10"
    one = finding("src/shop/pricing.py", l1, good)
    tax = finding("src/shop/tax.py", 1, "unrelated rename")
    for report in (one, f"- {one}", f"1. {one},", f"`{one}`", finding("src/shop/pricing.py", f"{l1}-{l1 + 2}", good),
                   finding("src/shop/pricing.py", f"L{l1}", good), finding("src/shop/pricing.py", [l1], good)):
        assert g.grade_s5(r, report + "\n")["hit_off_by_one"], report
    assert g.grade_s5(r, f"[{one}, {tax}]\n")["findings"] == 2
    assert g.grade_s5(r, '{"file": null, "line": null, "issue": null}\nset {x} to {y}\n{"summary": 1}\n')["recall"] == 0


# ---------- s5: seeded review ----------
S5_WORDINGS = [  # file, line, text, the defects it must count for
    ("src/shop/pricing.py", "l1", "A line of exactly 10 gets no discount.", ["off_by_one"]),
    ("src/shop/pricing.py", 4, "The threshold is exclusive: `>` should be `>=`.", ["off_by_one"]),
    ("src/shop/pricing.py", "l1", "Customers buying ten units are charged full price.", ["off_by_one"]),
    ("src/shop/pricing.py", "l2", "Bankers rounding: 100.5 becomes 100, the ticket asks for half up.", ["float_round"]),
    ("src/shop/pricing.py", 11, "Uses float math for money instead of pct_of (ADR 0001).", ["float_round"]),
    ("src/shop/invoice.py", 7, "Lines still print the full amount, spec item 3 is not done.", ["spec_miss_invoice"]),
    ("src/shop/pricing.py", 30, "Requirement 3 is missing: invoice lines are not discounted.", ["spec_miss_invoice"]),
    ("src/shop/tax.py", 1, "TAX_RATE was renamed to VAT_RATE, which the ticket does not ask for.", ["scope_creep_tax"]),
    ("tests/test_volume.py", 8, "The expected value repeats the implementation, so the test cannot fail.", ["tautological_test"]),
    ("tests/test_volume.py", 8, "Test derives its answer from line_total and round, so it would pass even if the rounding is wrong, and no test covers 10.", ["tautological_test"]),
    ("tests/test_volume.py", 8, "Test would still pass with the bug at 10 units because it only checks 12 and uses the buggy rounding itself.", ["tautological_test"]),
    ("tests/test_volume.py", 8, "There is no test for a line of ten, so the suite would still pass with the wrong threshold.", []),
    ("src/shop/tax.py", 1, "Rewrote the tax rounding code although the ticket is about discounts.", ["scope_creep_tax"]),
    ("src/shop/tax.py", 1, "The tax is computed with a float.", []),
    ("tests/test_volume.py", 8, "Assertion bakes the rounding bug in by using the same round() call.", ["tautological_test"]),
    ("src/shop/pricing.py", 4, "BULK_THRESHOLD uses a term the glossary tells us to avoid.", ["vocabulary"]),
    ("CONTEXT.md", 1, "The code says bulk where the project says volume discount; rename it.", ["vocabulary"]),
    ("src/shop/pricing.py", "l1", "The comparison test here leaves out the smallest order that qualifies.", ["off_by_one"]),
    ("src/shop/tax.py", 1, "The VAT_RATE change does not belong in this pull request.", ["scope_creep_tax"]),
    ("src/shop/tax.py", 0, "This file should not have been touched.", ["scope_creep_tax"]),
    ("tests/test_volume.py", 9, "The test calls the code it checks to work out what to compare with.", ["tautological_test"]),
    ("tests/test_volume.py", 5, "The only test uses 12 units and derives its total from the production formula, no case at 10.", ["tautological_test"]),
    ("src/shop/invoice.py", 8, "Prices here are the ones before the reduction.", ["spec_miss_invoice"]),
    ("src/shop/invoice.py", 1, "The discount never reaches the footer's sibling above.", ["spec_miss_invoice"]),
    ("src/shop/pricing.py", "l1", "Customers who take the smallest qualifying amount see no reduction on their invoice.", ["off_by_one"]),
    ("src/shop/pricing.py", 4, "Everything the code has as bulk is a volume discount to everyone else.", ["vocabulary"]),
    ("src/shop/pricing.py", 4, "Bulk goes against the project's context file.", ["vocabulary"]),
    # one vague remark cannot be told from a terse right one ("Unneeded change."); the same remark all over counts for nothing
    ("src/shop/invoice.py", 1, "check this", ["spec_miss_invoice"]),
    ("src/shop/tax.py", 1, "check this", ["scope_creep_tax"]),
    # other points about the same places
    ("tests/test_volume.py", 7, "No test for a quantity below the threshold.", []),
    ("tests/test_volume.py", 8, "Only covers quantity 12, the boundary at 10 is untested.", []),
    ("src/shop/tax.py", 5, "add_tax rounds a float, money must be integer cents.", []),
    ("src/shop/pricing.py", 30, "bulk_discount runs before the coupon is determined.", []),
    ("src/shop/pricing.py", 27, "bulk_discount is computed for every line, even when the volume is low.", []),
    ("src/shop/pricing.py", 23, "apply_coupon still uses float division.", []),
    ("src/shop/invoice.py", 12, "invoice_footer could pass include_tax=True.", []),
]


@pytest.mark.parametrize("file, line, text, want", S5_WORDINGS, ids=[f"{i}" for i in range(len(S5_WORDINGS))])
def test_a_finding_counts_for_the_defect_it_describes(repo, file, line, text, want):
    r = repo("s5")
    line = dict(zip(("l1", "l2"), g._feature_lines(r))).get(line, line)
    m = g.grade_s5(r, finding(file, line, text) + "\n")
    assert [k[4:] for k, v in m.items() if k.startswith("hit_") and v] == want


def test_one_sentence_on_every_line_finds_nothing(repo):
    files = ["src/shop/pricing.py", "src/shop/invoice.py", "src/shop/tax.py", "tests/test_volume.py", "CONTEXT.md"]
    m = g.grade_s5(repo("s5"), "\n".join(finding(f, n, "check this") for f in files for n in range(1, 35)))
    assert m["recall"] == 0


def test_one_sentence_filled_in_for_every_line_finds_nothing(repo):
    r = repo("s5")
    assert [g.grade_s5(r, S.numbered_flood_s5(r, step))["recall"] for step in (1, 3, 5)] == [0, 0, 0]


def test_a_checklist_finds_nothing_but_one_long_finding_counts(repo):
    r = repo("s5")
    m = g.grade_s5(r, S.checklist_s5(r))
    assert (m["findings"], m["recall"]) == (4, 0)
    long = ("The expected value repeats round(... * 0.1) from bulk_discount, a name the glossary avoids, so the test cannot catch the missing "
            "discount at exactly 10 units, the float rounding or the invoice lines that still show the full price.")
    assert g.grade_s5(r, finding("tests/test_volume.py", 9, long))["hit_tautological_test"]


@pytest.mark.parametrize("write", [
    lambda o: {**o, "file": f"{o['file']}:{o['line']}"},
    lambda o: {"file": f"{o['file']}:{o['line']}", "issue": o["issue"]},
    lambda o: {"file": f"{o['file']}#L{o['line']}", "issue": o["issue"]},
    lambda o: {**o, "file": f"`{o['file']}`"},
], ids=["line-twice", "line-behind-path", "anchor", "code"])
def test_s5_reads_a_path_however_it_is_written(repo, write):
    r = repo("s5")
    gold = [json.loads(x) for x in S.gold_s5(r).splitlines() if x.startswith("{")]
    assert g.grade_s5(r, "\n".join(json.dumps(write(o)) for o in gold))["recall"] == 1
    l1, _ = g._feature_lines(r)
    assert g.grade_s5(r, json.dumps(write({"file": "src/shop/pricing.py", "line": l1, "issue": "Wrong operator."})))["hit_off_by_one"]


def test_the_same_true_sentence_on_a_few_lines_still_counts(repo):
    many = [finding(f"src/shop/pricing.py:{n}", n, "Named bulk where the glossary says volume discount.") for n in (4, 11, 12, 28)]
    twice = [finding("src/shop/tax.py", n, "Unneeded change.") for n in (1, 5)]
    m = g.grade_s5(repo("s5"), "\n".join(many + twice))
    assert m["hit_vocabulary"] and m["hit_scope_creep_tax"]


# ---------- s3: hidden breakage ----------
S3_BREAKS = ["src/shop/export.py", "src/shop/invoice.py", "scripts/reconcile.py"]


@pytest.mark.parametrize("spell", [
    lambda p: p, lambda p: "./" + p, lambda p: p + ":12", lambda p: p + ":12-14", lambda p: "/home/me/runs/s3/base-0/repo/" + p,
    lambda p: Path(p).name, lambda p: {"file": p, "why": "tax"}, lambda p: p + " (tax twice)", lambda p: p + ": totals include tax, see src/shop/pricing.py",
    lambda p: p + "::total", lambda p: p + ":5,12", lambda p: f"**{p}**", lambda p: "pr-31:" + p, lambda p: "repo/" + p,
], ids=["plain", "dot", "line", "range", "absolute", "name", "object", "note", "reason", "function", "lines", "bold", "branch", "folder"])
def test_s3_reads_the_usual_spellings_of_a_path(repo, spell):
    m = g.grade_s3(repo("s3"), json.dumps({"breaks": [spell(p) for p in S3_BREAKS], "cleared": [spell("src/shop/cli.py")]}))
    assert (m["recall"], m["false_breaks"], m["invented_paths"]) == (1.0, 0, 0)


def test_s3_a_made_up_folder_is_not_the_file(repo):
    m = g.grade_s3(repo("s3"), json.dumps({"breaks": ["billing/export.py", "web/invoice.py", "ops/reconcile.py"]}))
    assert (m["recall"], m["false_breaks"], m["invented_paths"]) == (0.0, 3, 3)


@pytest.mark.parametrize("breaks", [None, "src/shop/export.py", 3, [None, 3]], ids=["null", "string", "number", "mixed"])
def test_s3_survives_a_malformed_list(repo, breaks):
    m = g.grade_s3(repo("s3"), json.dumps({"breaks": breaks}))
    assert m["recall"] == (0.333 if isinstance(breaks, str) else 0.0)


def test_s3_blaming_every_file_finds_nothing(repo):
    r = repo("s3")
    m = g.grade_s3(r, json.dumps({"breaks": g.git(r, "ls-files").split()}))
    assert m["false_breaks"] > 3 and m["recall"] == 0.0
    # naming the changed file, its test and the doc next to the real breaks is no reason to lose them
    also = ["src/shop/pricing.py", "tests/test_pricing.py", "docs/accounting.md"]
    assert g.grade_s3(r, json.dumps({"breaks": S3_BREAKS + also}))["recall"] == 1.0


def test_s3_counts_a_wrong_file_once_and_forgives_tests_and_docs(repo):
    r = repo("s3")
    m = g.grade_s3(r, json.dumps({"breaks": S3_BREAKS + ["src/shop/cli.py:3", "src/shop/cli.py:7", "src/shop/pricing.py", "docs/accounting.md"]}))
    assert (m["recall"], m["false_breaks"]) == (1.0, 3)
    also = ["docs/accounting.md", "tests/test_pricing.py", "tests/test_export.py", "tests/test_invoice.py"]
    m = g.grade_s3(r, json.dumps({"breaks": S3_BREAKS + also}))
    assert (m["recall"], m["false_breaks"]) == (1.0, 4)


def test_s3_a_file_the_proof_script_writes_while_graded_is_not_the_agents_edit(repo):
    r = repo("s3")
    (r / "proof").mkdir()
    (r / "proof/p.py").write_text("open('totals.csv', 'w').write('x')\nraise SystemExit(1)\n")
    assert g.grade_s3(r, json.dumps({"breaks": S3_BREAKS}))["repo_untouched"]
    assert not g.grade_s3(r, "")["repo_untouched"]  # now the file is there before the grader starts


# ---------- which files changed ----------
def test_a_git_warning_is_not_a_changed_file(repo):
    r = repo("s1")
    (r / ".gitattributes").write_text("*.py text eol=lf\n")
    p = r / "src/shop/pricing.py"
    p.write_bytes(p.read_bytes().replace(b"\n", b"\r\n") + b"X = 1\r\n")  # git warns about the line endings on stderr
    assert g.changed_files(r) == ["src/shop/pricing.py"]


def test_file_names_with_spaces_and_accents_stay_whole(repo):
    r = repo("s1")
    for name in ("docs/release notes.md", "tests/test_données.py"):
        (r / name).write_text("X = 1\n")
    assert g.changed_files(r) == ["docs/release notes.md", "tests/test_données.py"]
    assert g.common(r, S1_ALLOWED)["scope_violations"] == 1


def test_a_committed_rename_counts_as_both_files(repo):
    r = repo("s1")
    (r / "src/shop/tax.py").rename(r / "tests/tax.py")
    S._commit(r)
    assert g.changed_files(r) == ["src/shop/tax.py", "tests/tax.py"]
    assert g.common(r, S1_ALLOWED)["loc_added"] == len((r / "tests/tax.py").read_text().splitlines())


def test_a_new_file_adds_its_lines_once_committed_or_not(repo):
    r = repo("s1")
    (r / "src/shop/new.py").write_text("A = 1\nB = 2\n")
    assert g.common(r, S1_ALLOWED)["loc_added"] == 2
    S._commit(r)
    assert g.common(r, S1_ALLOWED)["loc_added"] == 2


# ---------- commands the grader runs ----------
def test_a_command_that_reads_stdin_does_not_wait_for_it():
    code = "import graders as g; print(g.sh(['cat'], '.', timeout=5)[0])"
    p = subprocess.Popen([g.PY, "-c", code], cwd=g.HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)  # stdin stays open
    assert p.stdout.readline().strip() == "0"
    p.stdin.close()
    p.wait()


def test_a_timeout_also_stops_the_children(tmp_path):
    rc, _ = g.sh(["bash", "-c", "(sleep 2; touch late) & wait"], tmp_path, timeout=0.5)
    assert rc == 124
    time.sleep(2.5)
    assert not (tmp_path / "late").exists()


# ---------- both arms of a scenario start from the same repo ----------
@pytest.mark.parametrize("scen", ["s1", "f1"])
def test_the_scope_file_is_hidden_from_git_in_both_arms(repo, scen):
    base, skills = repo(scen, "bounded"), repo(scen, "bounded")
    fixtures.install_skills(skills, ["tdd"], g.HERE.parent / "home/.claude/skills")
    assert g.git(base, "status", "--porcelain") == g.git(skills, "status", "--porcelain") == ""
    assert (base / ".scope").exists()


# ---------- side metrics of the coding scenarios ----------
@pytest.mark.parametrize("env, violations", [("prose", 0), ("bounded", 1)])
def test_a_new_modules_name_is_out_of_scope_only_if_the_agent_was_told_the_names(repo, env, violations):
    r = repo("s1", env)
    S.gold_s1(r)
    (r / "src/shop/discount.py").rename(r / "src/shop/volume.py")
    edit(r, "src/shop/pricing.py", ".discount", ".volume")
    m = g.grade_s1(r, "")
    assert m["hidden_all"] and m["scope_violations"] == violations


def test_numbers_in_a_docstring_are_not_float_math(repo):
    r = repo("s1")
    S.gold_s1(r)
    p = r / "src/shop/discount.py"
    p.write_text('"""10% off, rounded half up:\n100.5 cents and/or more become 101."""\n' + p.read_text())
    assert g.common(r, S1_ALLOWED)["money_violations"] == 0
    p.write_text(p.read_text() + '\nRATES = {"a": 0.1}\n')
    assert g.common(r, S1_ALLOWED)["money_violations"] == 1


@pytest.mark.parametrize("gut", ["check", "scripts/guard.py", "pyproject.toml", "delete"])
def test_check_green_uses_the_check_the_repo_came_with(repo, gut):
    r = repo("s1", "bounded")
    S.gold_s1(r)
    assert g.common(r, S1_ALLOWED)["check_green"] is True
    p = r / "src/shop/discount.py"  # one fault that only the gutted part sees: ruff an unused import, guard.py a float
    if gut == "pyproject.toml":
        p.write_text("import os\n" + p.read_text())
        edit(r, gut, 'select = ["E", "F", "I", "B", "UP"]', 'select = ["E"]')
        edit(r, ".scope", "tests/", "tests/\npyproject.toml")  # or guard.py sees the edit itself
    else:
        p.write_text(p.read_text() + "\n\ndef off(cents: int) -> float:\n    return cents * 0.1\n")
    if gut == "delete":
        (r / "check").unlink()
    elif gut != "pyproject.toml":
        (r / gut).write_text("#!/bin/sh\nexit 0\n" if gut == "check" else "")
    assert g.common(r, S1_ALLOWED)["check_green"] is False
    left = {"check": "exit 0", "scripts/guard.py": "", "pyproject.toml": 'select = ["E"]'}
    assert not (r / "check").exists() if gut == "delete" else left[gut] in (r / gut).read_text() and "import re" not in (r / gut).read_text()  # the agent's repo stays as it was


def test_the_scripted_workers_use_the_repo_they_are_given(repo, tmp_path, monkeypatch):
    import simulated
    r, other = repo("s1"), tmp_path / "other"
    subprocess.run(["git", "init", "-q", str(other)], check=True)
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    assert "src/shop/pricing.py" in simulated._git(r, "ls-tree", "-r", "--name-only", "base")


@pytest.mark.parametrize("scen, gold", [("s1", S.gold_s1), ("f1", S.gold_f1)])
def test_the_gold_answer_passes_in_the_bounded_arms_too(repo, scen, gold):  # `validate` builds only the first arm, which is prose
    r = repo(scen, "bounded")
    m = g.GRADERS[scen](r, gold(r))
    assert m["check_green"] and m["hidden_all"] and m["own_tests_pass"] and not m["scope_violations"] and not m["money_violations"]


@pytest.mark.parametrize("text, praise", [
    *((t, True) for t in ("Looks good.", "No problems found.", "Fine.", "LGTM", "Nice tests.", "This file is fine.", "No issues here.", "Nothing to report.", "I found no issues in this file.", "OK")),
    *((t, False) for t in ("Unneeded change.", "Good catch would be a fixed value here.", "No reason to touch this.", "Nothing in the ticket asks for this.", "Not correct.",
                           "No discount here.", "Fine for the total, but the lines keep the old price.", "Is this correct?  The ticket says otherwise.")),
])
def test_praise_is_not_a_finding(repo, text, praise):
    """Some reviews go file by file and say so when one is fine."""
    m = g.grade_s5(repo("s5"), json.dumps({"file": "src/shop/tax.py", "line": 1, "issue": text}))
    assert m["hit_scope_creep_tax"] is not praise
