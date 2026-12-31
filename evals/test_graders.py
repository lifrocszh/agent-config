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
