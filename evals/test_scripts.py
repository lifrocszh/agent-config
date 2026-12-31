"""Tests of the PR checks around the evals: scripts/ and the shell steps of .github/workflows/checks.yml.

  cd evals && .venv/bin/python -m pytest -q test_scripts.py
"""
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent


@pytest.mark.parametrize("line, bad", [
    ("Use `triage` first.", True), ("Use `/triage` first.", True), ("Use `$triage` first.", True), ("Then `codebase-inspector`.", True), ("Ask `/ask-matt`.", True),
    ("Then `/tdd`.", False), ("Sort by `priority`, triage later.", False), ("See `docs/triage`.", False),
])
def test_check_skills_finds_references_to_retired_skills(tmp_path, line, bad):
    (tmp_path / "scripts").mkdir()
    shutil.copy(REPO / "scripts/check-skills.py", tmp_path / "scripts")
    for d in ("skills/one", *(f"skills-archive/{n}" for n in ("triage", "codebase-inspector", "ask-matt"))):
        p = tmp_path / "home/.claude" / d / "SKILL.md"
        p.parent.mkdir(parents=True)
        p.write_text(f"---\nname: {p.parent.name}\ndescription: x\n---\n\n{line}\n")
    r = subprocess.run([sys.executable, str(tmp_path / "scripts/check-skills.py")], capture_output=True, text=True)
    assert r.returncode == bad and ("references removed skill" in r.stdout) == bad, r.stdout


# ---------------- checks.yml ----------------
CHECKS = (REPO / ".github/workflows/checks.yml").read_text()


def step(name):
    """The shell script of one workflow step."""
    m = re.search(rf"- name: {re.escape(name)}\n(?:(?!      - ).*\n)*?        run: (?:\|\n((?:          .*\n|\n)+)|(.*)\n)", CHECKS)
    return textwrap.dedent(m[1]) if m[1] else m[2]


def commit(repo, message, *add):
    """Commit everything in a new or existing repo; returns the commit."""
    git = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *a], cwd=repo, check=True, capture_output=True, text=True).stdout.strip()
    git("init", "-q")
    git("add", "-A")
    git("commit", "-q", "--allow-empty", "-m", message)
    return git("rev-parse", "HEAD")


def run_step(repo, name, base):
    script = step(name).replace("${{ github.event.pull_request.base.sha }}", base)
    return subprocess.run(["bash", "-e", "-c", script], cwd=repo, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "GITHUB_OUTPUT": str(repo / "out")})


@pytest.mark.parametrize("changed, run", [
    ("evals/graders.py", "true"), ("home/.claude/skills/wizard/SKILL.md", "true"), ("home/.claude/skills/wizard/é.md", "true"), ("scripts/check-skills.py", "true"),
    (".github/workflows/checks.yml", "true"), ("dashboard/server.py", "true"),
    ("README.md", "false"), ("home/.claude/skills-archive/x/SKILL.md", "false"), (None, "true"),
])
def test_the_evals_run_for_every_change_that_can_break_them(tmp_path, changed, run):
    """`trig` and `coverage` read the skills, so a renamed skill broke them on main with green checks. None: started by hand."""
    base = commit(tmp_path, "base")
    p = tmp_path / (changed or "x")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("x")
    commit(tmp_path, "change")
    run_step(tmp_path, "Compute whether evals changed", base if changed else "").check_returncode()
    assert (tmp_path / "out").read_text() == f"run={run}\n"


def test_the_evals_run_when_a_skill_moves_to_the_archive(tmp_path):
    """Git reports a move as one rename, by its new path."""
    old = tmp_path / "home/.claude/skills/wizard"
    old.mkdir(parents=True)
    (old / "SKILL.md").write_text("a skill\n" * 20)
    base = commit(tmp_path, "base")
    (tmp_path / "home/.claude/skills-archive").mkdir()
    old.rename(tmp_path / "home/.claude/skills-archive/wizard")
    commit(tmp_path, "archive it")
    run_step(tmp_path, "Compute whether evals changed", base).check_returncode()
    assert (tmp_path / "out").read_text() == "run=true\n"


@pytest.mark.parametrize("name", ["notes.txt", "é.txt", "two words.txt"])
def test_the_guard_finds_a_secret_whatever_the_file_is_called(tmp_path, name):
    base = commit(tmp_path, "base")
    (tmp_path / name).write_text("fine\n")
    commit(tmp_path, "no secret")
    assert run_step(tmp_path, "Run guards", base).returncode == 0
    (tmp_path / name).write_text("key = sk-" + "a" * 30 + "\n")
    commit(tmp_path, "secret")
    r = run_step(tmp_path, "Run guards", base)
    assert r.returncode == 1 and f"Possible secret added in {name}" in r.stdout, r.stdout + r.stderr


def test_a_loss_fails_the_gate_step(tmp_path):
    """The step pipes the gate through sed, so without pipefail its exit code is lost. Without --gate there is none."""
    (tmp_path / "evals/.venv/bin").mkdir(parents=True)
    py = tmp_path / "evals/.venv/bin/python"
    py.write_text('#!/bin/sh\necho "NOTE: $*"\ncase "$*" in *--gate*) exit 1;; esac\n')
    py.chmod(0o755)
    block = CHECKS[CHECKS.index("- name: Gate on skill losses"):].split("\n  dashboard-tests:")[0]
    flags = ["--noprofile", "--norc", "-eo", "pipefail"] if re.search(r"^ +shell: bash\b", block, re.M) else ["-e"]  # as GitHub starts it
    r = subprocess.run(["bash", *flags, "-c", step("Gate on skill losses")], cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1 and "::warning::" in r.stdout


def test_ci_runs_every_test_file_and_coverage():
    assert "test_*.py" in step("Test the harness") and "harness.py coverage" in step("Check that every skill named by an eval exists")
