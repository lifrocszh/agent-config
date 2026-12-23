#!/usr/bin/env python3
"""Which eval-covered skills does a list of changed files edit?

Reads repo-relative paths on stdin, prints one skill name per line (nothing if none).
"Covered" means some scenario in evals/scenarios.py lists the skill under `tests`, the same
mapping `harness.py coverage` uses. Any file in the skill's folder counts, because the harness
hashes the whole folder.

  git diff --name-only --no-renames <base>...<head> | python3 scripts/needs-laptop-run.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
from scenarios import SCENARIOS  # noqa: E402

PREFIX = "home/.claude/skills/"

covered = {skill for spec in SCENARIOS.values() for skill in spec["tests"]}
edited = set()
for line in sys.stdin:
    path = line.rstrip("\n")
    if path.startswith(PREFIX):
        name, slash, _ = path[len(PREFIX):].partition("/")
        if slash:
            edited.add(name)
for name in sorted(edited & covered):
    print(name)
