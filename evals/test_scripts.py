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
