#!/usr/bin/env python3
"""CI check for skill files under home/.claude/skills and .claude/skills.

Checks each SKILL.md frontmatter (delimiters, name, description, quoting,
name matches folder) and flags backticked references to removed skills.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILLS = REPO / "home" / ".claude" / "skills"
PROJECT_SKILLS = REPO / ".claude" / "skills"
ARCHIVE = REPO / "home" / ".claude" / "skills-archive"
REMOVED = ["unslop", "how", "why", *(p.name for p in ARCHIVE.glob("*/"))]  # the first three were deleted, not archived
REMOVED_RE = re.compile(r"`[/$]?(" + "|".join(map(re.escape, REMOVED)) + r")`")
KEY_RE = re.compile(r"^([A-Za-z0-9_-]+):(?:\s+(.*))?$")
BLOCK_MARKERS = {">", "|", ">-", "|-", ">+", "|+"}


def parse_frontmatter(lines, end):
    keys = {}
    current = None
    for line in lines[1:end]:
        if line[:1] in (" ", "\t"):
            if current:
                keys[current]["cont"].append(line.strip())
            continue
        m = KEY_RE.match(line)
        current = m.group(1) if m else None
        if m:
            keys[current] = {"value": (m.group(2) or "").strip(), "cont": []}
    return keys


def key_text(entry):
    value = entry["value"]
    if value in BLOCK_MARKERS:
        return " ".join(entry["cont"]).strip()
    return value.strip("\"'")


def check_skill(lines, folder):
    if not lines or lines[0] != "---":
        return ["first line is not ---"]
    end = next((i for i in range(1, len(lines)) if lines[i] == "---"), None)
    if end is None:
        return ["no closing --- line"]
    keys = parse_frontmatter(lines, end)
    problems = []
    for field in ("name", "description"):
        if field not in keys:
            problems.append(f"missing {field}")
        elif not key_text(keys[field]):
            problems.append(f"empty {field}")
    if "name" in keys:
        name = key_text(keys["name"])
        if name and name != folder:
            problems.append(f"name '{name}' does not match folder '{folder}'")
    for key, entry in keys.items():
        value = entry["value"]
        if value and value not in BLOCK_MARKERS and value[0] not in "\"'" and ": " in value:
            problems.append(f"'{key}' value contains ': ' (quote it)")
    return problems


def main():
    files = sorted(p for p in SKILLS.rglob("SKILL.md")
                   if "synced" not in p.relative_to(SKILLS).parts)
    existing = {p.parent.name for p in files}
    files += sorted(PROJECT_SKILLS.glob("*/SKILL.md"))
    problems = []
    for path in files:
        rel = path.relative_to(REPO).as_posix()
        lines = path.read_text(encoding="utf-8").splitlines()
        for problem in check_skill(lines, path.parent.name):
            problems.append(f"{rel}: {problem}")
        for number, line in enumerate(lines, 1):
            for m in REMOVED_RE.finditer(line):
                if m.group(1) not in existing:
                    problems.append(f"{rel}:{number}: references removed skill {m.group(1)}")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"ok: {len(files)} skills checked")
    return 0


if __name__ == "__main__":
    sys.exit(main())
