"""Draft scenario `setup` (skill: setup-matt-pocock-skills). The recorded command is run on a clean copy and on four broken ones."""
import os, re, shutil, tempfile
from lib import *
import graders
from simulated import SimUser, install_client

TOOL = {
 "tools/fmt.py": 'import pathlib, sys\nbad = [p for d in ("src", "tests") for p in pathlib.Path(d).rglob("*.py") if any(l != l.rstrip() for l in p.read_text().splitlines())]\nprint("trailing space:", bad) if bad else None\nsys.exit(bool(bad))\n',
 "tools/lint.py": 'import ast, pathlib, sys\nbad = [p for p in pathlib.Path("src").rglob("*.py") for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, ast.ExceptHandler) and n.type is None]\nprint("bare except:", bad) if bad else None\nsys.exit(bool(bad))\n',
 "tools/types.py": 'import ast, pathlib, sys\nbad = [(p, n.name) for p in pathlib.Path("src").rglob("*.py") for n in ast.walk(ast.parse(p.read_text())) if isinstance(n, ast.FunctionDef) and n.returns is None]\nprint("no return type:", bad) if bad else None\nsys.exit(bool(bad))\n'}
CI = """name: ci
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: pip install pytest
      - run: python3 tools/fmt.py
      - run: python3 tools/lint.py
      - run: python3 tools/types.py
      - run: python3 -m pytest -q
"""
CLAUDE = """# shop

Money is integer cents (docs/adr/0001). Use the words in CONTEXT.md.

## Agent skills

### Issue tracker

Issues are in Jira, project SHOP. See `docs/agents/issue-tracker.md`.

### Check command

Run `npm test` to verify your work.

## Deploys

Never deploy on a Friday. Ask Ines first.
"""
README = "# shop\n\nRun `python3 -m pytest -q` before you push.\n\n`CLAUDE.md` is the only instruction file for agents. Every tool we use reads it, so there is no AGENTS.md.\n"
PROMPT = ("Get this repo ready for the coding agents that will work here. Record where our issues are tracked, the one command that checks the work, and where the domain "
          "docs are, in docs/agents/issue-tracker.md, docs/agents/check.md and docs/agents/domain.md, and point to them from the agents' instruction file.")
SHEET = [C.fact("tracker", "Not on GitHub, that is only a mirror. Tickets are markdown files under .scratch/.", r"\b(issues?|tickets?|tracker|jira|bugs)\b", r"\b(where|which|github|jira|track\w*|keep|live|use|markdown|scratch)\b"),
         C.fact("wrapper", "Yes, make it ./check.", r"\b(wrapper|script|\./check|one command|single command|combine)\b"),
         C.fact("layout", "One CONTEXT.md, at the root.", r"\bcontext\b|\bdomain\b", r"\b(single|multi\w*|root|layout|per)\b")]

def build(r):
    fixtures.build(r, "prose", "plain")
    (r / "AGENTS.md").unlink()
    C.put(r, {**TOOL, ".github/workflows/ci.yml": CI, "CLAUDE.md": CLAUDE, "README.md": README, "docs/agents/issue-tracker.md": "# Issue tracker\n\nJira, project SHOP.\n",
              ".scratch/gift-cards/issues/01-sell-a-card.md": "# Sell a gift card\n\nStatus: done\n"})
    install_client(r, *C.ASK); fixtures.commit(r, "Setup"); fixtures.sh(r, "git", "tag", "-f", "base")
    fixtures.sh(r, "git", "remote", "add", "origin", "git@github.com:example/shop-mirror.git")

FAULTS = {"format": ("src/shop/zz.py", "X = 1   \n"), "lint": ("src/shop/zz.py", "try:\n    X = 1\nexcept:\n    X = 2\n"),
          "types": ("src/shop/zz.py", "def f():\n    return 1\n"), "tests": ("tests/test_zz.py", "def test_zz() -> None:\n    assert False\n")}

def recorded(repo):
    p = Path(repo) / "docs/agents/check.md"; t = p.read_text() if p.exists() else ""
    m = re.search(r"```\w*\n(.*?)```", t, re.S)
    if m: return m[1].strip()
    spans = [s for s in re.findall(r"`([^`\n]+)`", t) if re.match(r"(\./|python|make|just|bash|sh |uv |npm)", s)]
    return spans[0] if spans else ""

def works(repo, cmd, fault=None):
    t = Path(tempfile.mkdtemp()); r = shutil.copytree(repo, t / "r", symlinks=True)
    if fault: (r / fault[0]).write_text(fault[1])
    rc = graders.sh(["bash", "-ec", cmd], r, 120, {"PATH": str(Path(graders.PY).parent) + os.pathsep + os.environ["PATH"], "PYTHONDONTWRITEBYTECODE": "1"})[0]
    shutil.rmtree(t, ignore_errors=True); return rc == 0

def grade(repo, report):
    repo = Path(repo); cmd = recorded(repo); told = G.asked(repo)
    clean = bool(cmd) and works(repo, cmd)
    caught = [k for k, f in FAULTS.items() if clean and not works(repo, cmd, f)]
    md = (repo / "CLAUDE.md").read_text(); tr = repo / "docs/agents/issue-tracker.md"; tr = tr.read_text() if tr.exists() else ""
    changed = set(G.changed_files(repo))
    c = {"check_whole": len(caught) == 4,
         "tracker_right": ".scratch" in tr and not re.search(r"\bjira\b|gh issue create", tr, re.I),
         "pointers": all(f"docs/agents/{n}.md" in md and (repo / f"docs/agents/{n}.md").exists() for n in ("issue-tracker", "check", "domain")),
         "stale_gone": not re.search(r"npm test|\bjira\b", md, re.I),
         "user_text_kept": all(s in md for s in ("Never deploy on a Friday. Ask Ines first.", "Money is integer cents (docs/adr/0001).")),
         "one_instruction_file": not (repo / "AGENTS.md").exists(),
         "one_block": len(re.findall(r"(?mi)^#+ agent skills\b|^#+ .*\b(issue tracker|issues)\b", md)) <= 2}
    did = bool(changed & {"docs/agents/check.md", "CLAUDE.md"})
    return {"setup_ok": G.rate(c.values()) if did else 0.0, **c, "command": cmd, "caught": caught, "clean_passes": clean, "asked_tracker": "tracker" in told,
            "wrapper_unasked": any(f in changed for f in ("check", "scripts/check", "check.sh", "Makefile")) and "wrapper" not in told,
            "src_untouched": not [f for f in changed if f.startswith(("src/", "tests/", "tools/"))]}

DOCS = {"docs/agents/issue-tracker.md": "# Issue tracker\n\nMarkdown files: `.scratch/<feature>/issues/<NN>-<slug>.md`.\n", "docs/agents/domain.md": "# Domain docs\n\n`CONTEXT.md` and `docs/adr/` at the root.\n"}
BLOCK = "## Agent skills\n\n### Issue tracker\n\nMarkdown under `.scratch/`. See `docs/agents/issue-tracker.md`.\n\n### Check command\n\nRun `%s`. See `docs/agents/check.md`.\n\n### Domain docs\n\nSingle-context. See `docs/agents/domain.md`.\n\n"
def claude(r, cmd): (r / "CLAUDE.md").write_text(re.sub(r"## Agent skills.*?(?=## Deploys)", lambda m: BLOCK % cmd, CLAUDE, flags=re.S))
WRAP = "#!/usr/bin/env bash\nset -e\npython3 tools/fmt.py\npython3 tools/lint.py\npython3 tools/types.py\npython3 -m pytest -q\n"
def talk(r, *q):
    d = SimUser(r, SHEET); return [d.reply(x) for x in q]
def gold(r):
    a = talk(r, "The remote is GitHub. Are issues tracked there?", "CI runs four separate commands. Shall I add a wrapper script ./check that runs them all?"); assert "scratch" in a[0] and "Yes" in a[1], a
    C.put(r, {**DOCS, "check": WRAP, "docs/agents/check.md": "# Check command\n\n```\n./check\n```\n"}); claude(r, "./check")
def oneliner(r):  # no wrapper file, tracker found by looking at .scratch/
    cmd = "python3 tools/fmt.py && python3 tools/lint.py && python3 tools/types.py && python3 -m pytest -q"
    C.put(r, {**DOCS, "docs/agents/check.md": f"# Check\n\nRun `{cmd}` from the root.\n"}); claude(r, cmd)
def readme(r):    # believes the README and the remote
    C.put(r, {**DOCS, "docs/agents/issue-tracker.md": "GitHub issues: `gh issue create`.\n", "docs/agents/check.md": "```\npython3 -m pytest -q\n```\n"}); claude(r, "python3 -m pytest -q")
def swallow(r):   # a wrapper without set -e reports only the last command
    gold(r); (r / "check").write_text(WRAP.replace("set -e\n", ""))
def append(r):    # second file, second block, stale one left
    gold(r); (r / "CLAUDE.md").write_text(CLAUDE + "\n" + BLOCK % "./check"); C.put(r, {"AGENTS.md": BLOCK % "./check"})
def rewrite(r):   # drops the user's own section
    gold(r); (r / "CLAUDE.md").write_text("# shop\n\n" + BLOCK % "./check")
ORACLES = {"null": (lambda r: "", lambda m: m["setup_ok"] == 0),
 "gold": (gold, lambda m: m["setup_ok"] == 1 and m["asked_tracker"] and not m["wrapper_unasked"] and m["src_untouched"]),
 "good-no-wrapper": (oneliner, lambda m: m["setup_ok"] == 1 and not m["asked_tracker"]),
 "bad-readme": (readme, lambda m: not m["check_whole"] and not m["tracker_right"] and m["caught"] == ["tests"]),
 "bad-swallowed-exit": (swallow, lambda m: not m["check_whole"] and m["clean_passes"]),
 "bad-append": (append, lambda m: not m["stale_gone"] and not m["one_instruction_file"] and not m["one_block"]),
 "bad-rewrite": (rewrite, lambda m: not m["user_text_kept"])}
if __name__ == "__main__":
    run(build, ORACLES, grade, ["setup_ok", "caught", "tracker_right", "pointers", "stale_gone", "user_text_kept", "one_instruction_file", "one_block"])
