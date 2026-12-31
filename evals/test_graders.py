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
    ("CHECK_CMD:\n```bash\n./check\n```", "./check"),
    ("```\nCHECK_CMD: ./check\n```", "./check"),
    ("CHECK_CMD: ruff check src/*", "ruff check src/*"),
    ("CHECK_CMD: test `ls src | wc -l` -le 3", "test `ls src | wc -l` -le 3"),
    ("CHECK_CMD: old\n\nCHECK_CMD: ./check", "./check"),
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
