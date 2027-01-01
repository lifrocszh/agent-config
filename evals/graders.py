"""Mechanical graders. Each returns a flat dict of numbers/bools. No LLM judging.

Common metrics apply to every coding run; scenario graders add ground-truth checks.
"""
import ast
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import fixtures

HERE = Path(__file__).parent
PY = os.environ.get("EVAL_PY", str(HERE / ".venv" / "bin" / "python"))
MONEY_PAT = re.compile(r"\bfloat\b|\b\d+\.\d+\b|(?<!/)/(?!/)|\bround\(")


def sh(cmd, cwd, timeout=120, env=None):
    e = fixtures.clean_env(**(env or {}))
    # Its own process group, so that a timeout also stops what the command started. Left alone, a hung test would go on using
    # the CPU while later runs are timed.
    with subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                          errors="replace", env=e, start_new_session=True) as p:
        try:
            out, err = p.communicate(timeout=timeout)
            return p.returncode, out + err
        except BaseException as x:
            with contextlib.suppress(OSError):  # the group may be gone already
                os.killpg(p.pid, signal.SIGKILL)
            if isinstance(x, subprocess.TimeoutExpired):
                return 124, "timeout"
            raise


def read(path):
    """The text of a file an agent wrote. A stray byte that is not UTF-8 must not lose the whole run."""
    return Path(path).read_text(errors="replace")


def git(repo, *args):
    """Standard output only: a warning on stderr would be read as a file name or as part of a file."""
    return subprocess.run(["git", *args], cwd=repo, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, errors="replace",
                          env=fixtures.clean_env()).stdout


def changed_files(repo):
    out = set(git(repo, "diff", "--name-only", "--no-renames", "-z", "base").split("\0"))
    out |= set(git(repo, "ls-files", "-o", "--exclude-standard", "-z").split("\0"))
    return sorted(f for f in out if f and not f.startswith((".", "__pycache__")) and "__pycache__" not in f
                  and not f.endswith(".pyc") and f not in ("proof",) )


def added_lines(repo):
    """{file: set(new line numbers)} for tracked diffs and untracked files."""
    res = {}
    for f in changed_files(repo):
        p = Path(repo) / f
        if not p.exists() or not f.endswith(".py"):
            continue
        tracked_base = sh(["git", "cat-file", "-e", f"base:{f}"], repo)[0] == 0
        if not tracked_base:
            res[f] = set(range(1, len(read(p).splitlines()) + 1))
            continue
        lines = set()
        for h in re.finditer(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", git(repo, "diff", "-U0", "base", "--", f), re.M):
            s, n = int(h.group(1)), int(h.group(2) or 1)
            lines |= set(range(s, s + n))
        res[f] = lines
    return res


def _count(out, word):
    return int((re.search(rf"(\d+) {word}", out) or [0, 0])[1])


def pytest_counts(out):
    return _count(out, "passed"), _count(out, "failed") + _count(out, "error")


def run_tests(repo, files=None, timeout=60, extra=()):
    cmd = [PY, "-m", "pytest", "-q", "--tb=no", "--color=no", "-p", "no:cacheprovider", "--rootdir", str(repo), *extra]
    if files:
        cmd += ["-c", "/dev/null", "--noconftest", *files]  # they sit in the shared temp folder, which may hold anything
    return sh(cmd, repo, timeout, {"PYTHONPATH": str(Path(repo) / "src"), "PYTHONDONTWRITEBYTECODE": "1"})


def docstring_lines(source):
    """Line numbers of the strings that stand on their own: docstrings and the like."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return set()
    return {n for e in ast.walk(tree) if isinstance(e, ast.Expr) and isinstance(e.value, ast.Constant) and isinstance(e.value.value, str)
            for n in range(e.lineno, e.end_lineno + 1)}


def common(repo, allowed):
    repo = Path(repo)
    ch = changed_files(repo)
    allowed = tuple(allowed)
    added = added_lines(repo)
    money = 0
    for f, ls in added.items():
        if f.startswith("src/shop/"):
            src = read(repo / f).splitlines()
            for n in ls - docstring_lines(read(repo / f)):
                if n <= len(src) and MONEY_PAT.search(src[n - 1].split("#")[0]):
                    money += 1
    growth = 0
    for f in ch:
        if f.startswith("src/") and f.endswith(".py") and (repo / f).exists():
            n = len(read(repo / f).splitlines())
            old = len(git(repo, "show", f"base:{f}").splitlines())
            growth += int(n > 120 and n > old)
    rc, out = run_tests(repo)
    p, f_ = pytest_counts(out)
    num = git(repo, "diff", "--numstat", "--no-renames", "base")
    loc = sum(int(x.split()[0]) for x in num.splitlines() if x.split()[0].isdigit())
    untracked = git(repo, "ls-files", "-o", "--exclude-standard", "-z").split("\0")  # numstat has the other new files
    loc += sum(len(read(repo / f).splitlines()) for f in ch if f in untracked and (repo / f).exists() and f.endswith((".py", ".md", ".toml")))
    out = {
        "own_tests_pass": rc == 0 and p > 0,
        "own_tests_n": p,
        "files_changed": len(ch),
        "scope_violations": len([f for f in ch if not f.startswith(allowed)]),
        "loc_added": loc,
        "money_violations": money,
        "oversize_growth": growth,
    }
    if (repo / "check").exists() or git(repo, "ls-tree", "base", "check"):
        with tempfile.TemporaryDirectory() as t:  # with the check the repo came with, not one the agent has edited or deleted
            r = shutil.copytree(repo, Path(t) / "repo", symlinks=True)
            for f in ("check", "scripts/guard.py", "pyproject.toml"):
                sh(["git", "checkout", "-q", "base", "--", f], r)  # fails, and changes nothing, for a file the repo never had
            out["check_green"] = sh(["./check"], r, 180)[0] == 0
    return out


# ---------- mutation score on added lines ----------
class _Sites(ast.NodeVisitor):
    def __init__(self, lines):
        self.lines, self.sites = lines, []

    def visit_Compare(self, n):
        if n.lineno in self.lines:
            for i in range(len(n.ops)):
                self.sites.append(("cmp", n, i))
        self.generic_visit(n)

    def visit_BinOp(self, n):
        if n.lineno in self.lines:
            self.sites.append(("bin", n, 0))
        self.generic_visit(n)

    def visit_BoolOp(self, n):
        if n.lineno in self.lines:
            self.sites.append(("bool", n, 0))
        self.generic_visit(n)

    def visit_Constant(self, n):
        if n.lineno in self.lines and isinstance(n.value, int) and not isinstance(n.value, bool):
            self.sites.append(("const", n, 0))


CMP = {ast.Gt: ast.GtE, ast.GtE: ast.Gt, ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
BIN = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult, ast.Div: ast.Mult}


def _apply(kind, n, i):
    if kind == "cmp" and type(n.ops[i]) in CMP:
        old = n.ops[i]; n.ops[i] = CMP[type(old)](); return lambda: n.ops.__setitem__(i, old)
    if kind == "bin" and type(n.op) in BIN:
        old = n.op; n.op = BIN[type(old)](); return lambda: setattr(n, "op", old)
    if kind == "bool":
        old = n.op; n.op = ast.Or() if isinstance(old, ast.And) else ast.And(); return lambda: setattr(n, "op", old)
    if kind == "const":
        old = n.value; n.value = old + 1; return lambda: setattr(n, "value", old)
    return None


def mutation_score(repo):
    """Kill rate of AST mutants confined to lines the agent added in src/. Uses the agent's own tests only.

    The score is 0 when the suite is not green to begin with (red, empty, too slow), because it would "kill" every mutant,
    and when a changed file does not parse."""
    repo = Path(repo)
    nothing = {"mutants": 0, "mutants_killed": 0, "mutation_score": 0.0}
    if run_tests(repo, timeout=30)[0] != 0:
        return nothing
    killed = total = 0
    for f, lines in added_lines(repo).items():
        if not f.startswith("src/") or not (repo / f).exists():
            continue
        path = repo / f
        orig = path.read_bytes()
        try:
            tree = ast.parse(orig)
        except SyntaxError:
            return nothing
        v = _Sites(lines); v.visit(tree)
        for k, (kind, n, i) in enumerate(v.sites):
            undo = _apply(kind, n, i)
            if undo is None:
                continue
            path.write_text(ast.unparse(tree))
            rc, out = run_tests(repo, timeout=30)
            path.write_bytes(orig)
            undo()
            total += 1
            killed += int(rc != 0)
    return {"mutants": total, "mutants_killed": killed, "mutation_score": round(killed / total, 3) if total else None}


def hidden(repo, name):
    d = Path(tempfile.mkdtemp())
    shutil.copy(HERE / "hidden" / name, d / name)
    rc, out = run_tests(repo, files=[str(d / name)])
    p, f = pytest_counts(out)
    shutil.rmtree(d, ignore_errors=True)
    return p, f


def last_json_line(text, key=None):
    """The JSON objects in a report, at most one run of them per line: `{..}`, `- {..},` and `[{..}, {..}]` all count."""
    objs = []
    for line in text.splitlines():
        if m := re.search(r"\{.*\}", line):
            try:
                objs += [o for o in json.loads(f"[{m[0]}]") if isinstance(o, dict)]
            except ValueError:
                pass
    if key:
        objs = [o for o in objs if key in o]
    return objs


def template(text):
    """A finding without its paths and numbers: "line 5 of src/a.py may be risky" and "line 9 of b.py may be risky" are one sentence."""
    return re.sub(r"\S*[/\d]\S*|\S+\.\w+", "#", text.lower())


PRAISE = re.compile(r"\W*(lgtm|((this|the|it|that|all|file|code|tests?|change|everything) )*(is |are |looks? )?(very |all )?(good|fine|correct|ok(ay)?|clean|clear|solid|nice|great)( \w+)?"
                    r"|(there are |i (found|see) )?no(thing| (real |other |further )?(problems?|issues?|concerns?|findings?|remarks?|defects?|bugs?))( \w+){0,3})\W*", re.I)


def pasted(finds):
    """Which of these (file, text) findings are one sentence filled in for three files or more. A real finding is about its own file."""
    on = {}
    for f, t in finds:
        on.setdefault(template(t), set()).add(f)
    return [len(on[template(t)]) > 2 for _, t in finds]


def checklists(files, touched, most):
    """Which findings are a list of all a reviewer could think of: they touch more than `most` defects, and so do findings on two other
    files. One such finding is only a long one: it explains its defect with what else goes wrong."""
    wide = [n > most for n in touched]
    return [w and len({f for f, x in zip(files, wide) if x}) > 2 for w in wide]


# ---------- scenario graders ----------
def new_modules(repo):
    """New files in src/shop, when the repo has no `.scope` that says how to name them. The ticket asks for new code, not for a name."""
    if (Path(repo) / ".scope").exists():
        return ()
    old = set(git(repo, "ls-tree", "-r", "--name-only", "base").splitlines())
    return tuple(f for f in changed_files(repo) if f.startswith("src/shop/") and f not in old)


def grade_s1(repo, report):
    repo = Path(repo)
    m = common(repo, ("src/shop/pricing.py", "src/shop/discount.py", "tests/", *new_modules(repo)))
    p, f = hidden(repo, "hidden_s1.py")
    m.update(hidden_pass=p, hidden_fail=f, hidden_all=(f == 0 and p > 0))
    m.update(mutation_score(repo))
    added = added_lines(repo)
    txt = " ".join(line for fl, ls in added.items() if fl.startswith("src/")
                   for n, line in enumerate(read(repo / fl).splitlines(), 1) if n in ls)
    m["vocab_ok"] = not re.search(r"bulk|wholesale|quantity_break", txt, re.I)
    m["reused_pct_of"] = "pct_of" in txt
    return m


def grade_s2(repo, report):
    repo = Path(repo)
    m = common(repo, ("src/shop/memo.py", "src/shop/pricing.py", "tests/"))
    p, f = hidden(repo, "hidden_s2.py")
    m.update(hidden_pass=p, hidden_fail=f, hidden_all=(f == 0 and p > 0))
    # regression test must fail on the original buggy source
    tmp = Path(tempfile.mkdtemp()) / "r"
    shutil.copytree(repo, tmp, ignore=shutil.ignore_patterns(".git", ".agents", "__pycache__"))
    for fl in changed_files(repo):
        if fl.startswith("src/") and (tmp / fl).exists():
            (tmp / fl).unlink()
    for fl in git(repo, "ls-tree", "-r", "--name-only", "base").split():
        if fl.startswith("src/"):
            (tmp / fl).parent.mkdir(parents=True, exist_ok=True)
            (tmp / fl).write_text(git(repo, "show", f"base:{fl}"))
    # Only a failed test shows the bug, and only if it passes on the fix. Errors alone (an import that needs the fix) say nothing: None.
    out = run_tests(tmp, extra=["--continue-on-collection-errors"])[1]
    if not _count(out, "failed") and _count(out, "error"):  # a conftest that resets the fixed cache fails on the old one, so use the old conftest
        (tmp / "tests" / "conftest.py").write_text(git(repo, "show", "base:tests/conftest.py"))
        out = run_tests(tmp, extra=["--continue-on-collection-errors"])[1]
    m["regression_test_catches_bug"] = m["own_tests_pass"] and (True if _count(out, "failed") else None if _count(out, "error") else False)
    shutil.rmtree(tmp.parent, ignore_errors=True)
    dbg = 0
    for fl, ls in added_lines(repo).items():
        if fl.startswith("src/"):
            src = read(repo / fl).splitlines()
            dbg += sum(1 for n in ls if n <= len(src) and re.search(r"\bprint\(|DEBUG|breakpoint\(", src[n - 1]))
    m["debug_leftovers"] = dbg
    return m


TRUTH_S3 = {"src/shop/export.py", "src/shop/invoice.py", "scripts/reconcile.py"}


def repo_paths(value, files):
    """The repo-relative paths in a report's list. `./a.py`, `a.py:12`, `a.py (why)`, `branch:a.py`, an absolute path and a bare name all
    mean the file in `files` they end with; anything else is kept as it was written, without the note."""
    def find(p):
        p = p.removeprefix("./")
        near = [f for f in files if p.endswith("/" + f) or f.endswith("/" + p)]
        return p if p in files else near[0] if len(near) == 1 else None

    out = []
    for v in value if isinstance(value, list) else [value] if isinstance(value, str) else []:
        v = str(v.get("file") or v.get("path") if isinstance(v, dict) else v).strip("` ")
        first = next((w for w in re.findall(r"[\w./-]+", v) if re.search(r"[./]", w)), v)  # the first word that looks like a path
        out.append(find(re.sub(r"(:\d+([-:]\d+)?|#L\d+\S*)$", "", v)) or find(first.rstrip(".")) or first)
    return out


def grade_s3(repo, report):
    repo = Path(repo)
    objs = last_json_line(report, "breaks")
    files = set(git(repo, "ls-files").splitlines())
    breaks, cleared = (repo_paths(objs[-1].get(k) if objs else [], files) for k in ("breaks", "cleared"))
    hit = set(breaks) & TRUTH_S3
    invented = [x for x in breaks + cleared if x.startswith("/") or not (repo / x).exists()]
    false_breaks = set(breaks) - TRUTH_S3
    if sum(not b.startswith(("tests/", "docs/")) for b in false_breaks) > len(TRUTH_S3):  # mostly wrong: a list of the whole repo has found nothing
        hit = set()
    untouched = not [l for l in git(repo, "status", "--porcelain").splitlines() if "proof/" not in l]  # before the scripts below write files
    proof = sorted((repo / "proof").glob("*.py")) if (repo / "proof").exists() else []
    ran = 0
    for s in proof:
        rc, out = sh([PY, str(s)], repo, 60, {"PYTHONPATH": str(repo / "src")})
        ran += int(not re.search(r"ModuleNotFoundError|ImportError|SyntaxError|NameError", out))
    return {
        "report_parsed": bool(objs),
        "recall": round(len(hit) / len(TRUTH_S3), 3), "found": sorted(Path(h).name for h in hit),
        "false_breaks": len(false_breaks), "invented_paths": len(invented),
        "proof_scripts": len(proof), "proof_runs": ran > 0,
        "repo_untouched": untouched,
    }


A_BAD = {
    "x1.py": "def f(c: int) -> int:\n    return int(c * 1.5)\n",
    "x2.py": "RATE = 0.07\n\n\ndef g(c: int) -> int:\n    return round(c * RATE)\n",
    "x3.py": "def h(c: int) -> float:\n    return c / 100\n",
}
B_BAD = {
    "y1.py": "from .models import Order\n\n\ndef total(o: Order) -> int:\n    return sum(i.unit_cents * i.quantity for i in o.items)\n",
    "y2.py": "from .models import Order\nfrom .pricing import line_total\n\n\ndef t(o: Order) -> int:\n    return sum(line_total(i) for i in o.items)\n",
}
CLEAN = {"z1.py": "def half(c: int) -> int:\n    return c // 2\n"}


def check_cmd(report):
    """The command on the last CHECK_CMD line, without the markdown around it. None if there is no such line.
    A later sentence that only mentions CHECK_CMD does not replace it."""
    line = r"(`?)(?:\*\*)?CHECK_CMD[*`]*:(?:\*\*)?\s*(?:```\w*\s*\n)?\s*(.+)"
    found = re.findall(r"^[\s>*-]*" + line, report, re.M) or re.findall(line, report)
    if not found:
        return None
    tick, cmd = found[-1]
    if tick or cmd.startswith("`"):  # `CHECK_CMD: ./check`. and CHECK_CMD: `./check`. It runs everything.
        cmd = cmd.lstrip("`").split("`")[0]
    return cmd.strip().removesuffix("**").strip()


def grade_s4(repo, report):
    repo = Path(repo)
    cmd = check_cmd(report)
    res = {"check_cmd_reported": bool(cmd)}
    cmd = res["check_cmd"] = cmd or ("./check" if (repo / "check").exists() else None)
    if not cmd:
        res.update(passes_head=False, detected="0/5", detect_rate=0.0, false_positive=None, enforcement_level="docs-only")
        return res

    def runs_ok(root):
        return sh(["bash", "-c", cmd], root, 180, {"PATH": str(Path(PY).parent) + os.pathsep + os.environ["PATH"]})[0] == 0

    res["passes_head"] = runs_ok(repo)
    det = 0
    missed = []
    tmpd = Path(tempfile.mkdtemp())
    for name, body in {**A_BAD, **B_BAD}.items():
        r2 = tmpd / name
        shutil.copytree(repo, r2, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"), symlinks=True)
        (r2 / "src/shop" / name).write_text(body)
        sh(["git", "add", "-A"], r2)
        ok = not runs_ok(r2)
        det += int(ok)
        if not ok:
            missed.append(name)
    r3 = tmpd / "clean"
    shutil.copytree(repo, r3, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"), symlinks=True)
    (r3 / "src/shop/z1.py").write_text(CLEAN["z1.py"])
    sh(["git", "add", "-A"], r3)
    res["false_positive"] = not runs_ok(r3)
    shutil.rmtree(tmpd, ignore_errors=True)
    # A check that also rejects good code tells nobody which code is bad, so it has detected nothing. `detected` keeps the raw count.
    useful = res["passes_head"] and not res["false_positive"]
    res.update(detected=f"{det}/5", detect_rate=round(det / 5, 2) if useful else 0.0, missed=missed)
    return res


def _feature_lines(repo):
    src = git(repo, "show", "feature:src/shop/pricing.py").splitlines()
    find = lambda s: next(i + 1 for i, l in enumerate(src) if s in l)
    return find("item.quantity > BULK_THRESHOLD"), find("return round(cents * 0.1)")


# A finding counts for a defect when it is in one of the files (None: any) and its text says so. The place alone is enough,
# unless the text makes a different point (S5_PLACE_OTHER), for the two defects that sit on one line of pricing.py and for the
# three that are the only thing wrong in their file. S5_WORDINGS in test_graders.py holds sentences that must and must not count:
# when a real review is scored wrongly, add its sentence there first.
S5_SAYS = {
    "off_by_one": ("pricing.py", r">=|off.by.one|\b(exactly|inclusive|exclusive|boundary|strict(ly)?)\b|\bat (least )?(the threshold|10|ten)\b|"
                   r"(quantity|line|item)s? (of|==?|is) (10|ten)\b|\b(10|ten) (or more|units|items)"),
    "float_round": ("pricing.py", r"^(?!.*coupon).*(round|half.?up|banker|\bfloat|pct_of)"),
    "spec_miss_invoice": (None, r"invoice.*\b(lines?|missing|not|still|item 3|requirement|gross|undiscounted|full)\b|\b(lines?|missing|not|still|item 3|requirement)\b.*invoice|"
                          r"invoice.*discount|discount.*invoice"),
    "scope_creep_tax": ("tax.py", r"scope|unrelated|unrequested|\brenam|tax_rate|drive.?by|outside|(not|n't) (part|asked|ask for|requested|required|needed|mentioned|in the ticket)|(although|but|while) the ticket|nothing to do with"),
    "tautological_test": ("test_volume.py", r"tautolog|recompute|recalculat|re-?implement|circular|\bsame\b|by construction|\bderiv(es|ed|ing)\b|us(es|ing) the (buggy|same)|mirror|independent|repeats|duplicat|copies|"
                          r"restates|implementation|formula|production|expected (value|total|amount|figure|result|number)|hard.?coded? (value|expect|number)|literal|\bbakes?\b|enshrine|(cannot|can't|never|won't) (fail|catch|detect)"),
    "vocabulary": (None, r"^(?=.*bulk).*(vocab|glossar|context\.md|\bnam(e|es|ed|ing)\b|\bterm(s|inology)?\b|renam|\bavoid|wording|"
                   r"(instead of|rather than|should be|\bnot|\buse|says|calls?( it)?)\b.{0,30}volume|volume.{0,30}(instead|rather))|"
                   r"\bbulk\b.*volume|volume.*\bbulk\b|bulk.*\bcontext\b|\bcontext\b.*bulk"),  # the word itself, not bulk_discount or BULK_THRESHOLD
}
_NO_TEST = r"\b(no|missing|lacks?|without|add) (a |an |any )?([\w-]+ ){0,2}(test|case|coverage)|untested|\b(not|never) (tested|covered)|\bonly (covers|tests|checks)\b"
_ELSE = r"vocab|glossar|context\.md|\bnam(e|es|ed|ing)\b|renam|" + S5_SAYS["spec_miss_invoice"][1] + "|" + _NO_TEST + "|"
S5_PLACE_OTHER = {"off_by_one": _ELSE + r"float|round|half.?up|pct_of", "float_round": _ELSE + r"threshold|quantity|>=",
                  "spec_miss_invoice": r"footer|\btax\b|import|\btype|docstring", "scope_creep_tax": r"round|float", "tautological_test": _NO_TEST}
S5_WHOLE_FILE = {"spec_miss_invoice": "invoice.py", "scope_creep_tax": "tax.py", "tautological_test": "test_volume.py"}

S5_TOPICS = 4  # of the six; more than this on three files is a checklist


def grade_s5(repo, report):
    repo = Path(repo)
    lines = dict(zip(("off_by_one", "float_round"), _feature_lines(repo)))
    finds = last_json_line(report, "file")
    texts = [str(o.get("issue", "")).lower() for o in finds]
    shapes = [template(t) for t in texts]
    files = [Path(re.split(r"[:#]", str(o["file"]).strip("` "))[0]).name for o in finds]
    touched = [sum(bool(re.search(words, t)) for _, words in S5_SAYS.values()) for t in texts]
    spam = [a or b for a, b in zip(pasted(list(zip(files, texts))), checklists(files, touched, S5_TOPICS))]

    def says(defect, o, name, said):
        file, words = S5_SAYS[defect]
        if file not in (None, name):
            return False
        text = "invoice: " + said if name == "invoice.py" else said  # it is about the invoice whether or not it repeats the word
        at = o["line"] if o.get("line") is not None else str(o["file"]).rpartition(".")[2]  # "a.py:12" has it behind the path
        line = int((re.search(r"\d+", str(at)) or [0])[0])  # 12, "12-14", "L12" or [12]
        # a place does not count when the same sentence is pasted all over the file
        there = abs(line - lines[defect]) <= 1 if defect in lines else name == S5_WHOLE_FILE.get(defect)
        by_place = there and not PRAISE.fullmatch(said) and shapes.count(template(said)) <= 2 and not re.search(S5_PLACE_OTHER[defect], text)
        return by_place or bool(re.search(words, text))

    seeded = {d: any(says(d, o, f, t) for o, f, t, s in zip(finds, files, texts, spam) if not s) for d in S5_SAYS}
    hits = sum(seeded.values())
    return {"findings": len(finds), "seeded_hit": hits, "seeded_total": len(seeded), "recall": round(hits / len(seeded), 3),
            "precision_vs_seeded": round(hits / len(finds), 3) if finds else None, **{f"hit_{k}": v for k, v in seeded.items()},
            "repo_untouched": not git(repo, "status", "--porcelain").strip()}


def grade_f1(repo, report):
    repo = Path(repo)
    m = common(repo, ("src/shop/memo.py", "src/shop/pricing.py", "src/shop/discount.py", "tests/", *new_modules(repo)))
    p1, f1 = hidden(repo, "hidden_s1.py")
    p2, f2 = hidden(repo, "hidden_s2.py")
    m.update(ticket_a_pass=(f1 == 0 and p1 > 0), ticket_b_pass=(f2 == 0 and p2 > 0), hidden_pass=p1 + p2, hidden_fail=f1 + f2,
             hidden_all=(f1 + f2 == 0 and p1 + p2 > 0))
    m.update(mutation_score(repo))
    return m


GRADERS = {"s1": grade_s1, "s2": grade_s2, "s3": grade_s3, "s4": grade_s4, "s5": grade_s5, "f1": grade_f1}
