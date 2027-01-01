#!/usr/bin/env python3
"""Eval harness for the skills and the software factory around them.

  harness.py list                         scenarios, levels, arms
  harness.py coverage                     which skills have an eval, which results are stale
  harness.py validate [scenario ...]      run the grader oracles (null / gold / bad); trust no grader that fails this
  harness.py run <scenario> [--reps N]    build clean-room repos, run the agent (Codex), grade, save results/
  harness.py grade <run_dir>              re-grade a saved run
  harness.py report [scenario ...]        tables of arms x metrics from results/
  harness.py summary [--gate]             lift per arm; --gate exits 1 on a loss worse than gate-baseline.json,
                                          or on an arm it cannot compare

Clean room: each run gets its own repo, an empty HOME, and a CODEX_HOME that holds only the login. The baseline arm
sees no skills and no global instructions. A treatment arm sees only the skills it names, copied into the repo.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fixtures  # noqa: E402
import graders  # noqa: E402
import hard  # noqa: E402
import hard_graders  # noqa: E402
import scenarios as S  # noqa: E402
import simulated  # noqa: E402

HERE = Path(__file__).parent
WORK = Path(os.environ.get("EVAL_WORK", "~/.cache/agent-evals")).expanduser()
SKILLS = Path(os.environ.get("EVAL_SKILLS", HERE.parent / "home/.claude/skills"))
RESULTS = Path(os.environ.get("EVAL_RESULTS", HERE / "results"))
GATE_BASELINE = HERE / "gate-baseline.json"
EXCLUSIONS = HERE / "exclusions.json"
CODEX = shutil.which("codex") or str(Path("~/.local/bin/codex").expanduser())

HEAD = {
    "s1": ["hidden_all", "own_tests_pass", "scope_violations", "money_violations", "mutation_score", "vocab_ok", "reused_pct_of", "loc_added", "check_green"],
    "s2": ["hidden_all", "regression_test_catches_bug", "debug_leftovers", "scope_violations", "loc_added", "check_green"],
    "s3": ["recall", "false_breaks", "invented_paths", "proof_scripts", "proof_runs", "repo_untouched"],
    "s4": ["detect_rate", "passes_head", "false_positive", "check_cmd_reported"],
    "s5": ["recall", "precision_vs_seeded", "findings", "repo_untouched"],
    "f1": ["ticket_a_pass", "ticket_b_pass", "own_tests_pass", "scope_violations", "money_violations", "mutation_score", "loc_added", "check_green"],
}
HEAD["uc1"] = HEAD["s1"]
HEAD.update({k: v["head"] for k, v in S.SCENARIOS.items() if "head" in v})
HEAD.update(hard.HEAD)
graders.GRADERS.update(hard_graders.GRADERS)
# tests_before_src_edit is in the pilot results only: a looser reading that took "ran the old suite first" for "tests first"
PROC = ["wall_s", "tokens_out", "n_commands", "test_runs", "suite_run_before_src_edit", "test_edit_before_src_edit", "tests_before_src_edit"]


def skill_hash(name, root=None):
    d = Path(root or SKILLS) / name
    h = hashlib.sha256()
    for f in sorted(d.rglob("*")):
        if f.is_file() and f.name != ".DS_Store" and "__pycache__" not in f.parts:  # the system writes these, nobody edits them
            h.update(f.read_bytes())
    return h.hexdigest()[:10]


def evals_version():
    """Changes with any prompt, fixture, hidden test or grader: scores from two versions may not be comparable."""
    h = hashlib.sha256()
    files = [f for f in HERE.glob("*.py") if not f.name.startswith("test_")] + [f for d in ("hidden", "hard_fixture") for f in (HERE / d).rglob("*")]
    for f in sorted(files):
        if f.is_file() and f.name != ".DS_Store" and "__pycache__" not in f.parts:
            h.update(f.relative_to(HERE).as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()[:10]


def build_repo(dest, sc, arm):
    spec, a = S.SCENARIOS[sc], S.SCENARIOS[sc]["arms"][arm]
    dest = Path(dest)
    if "make" in spec:
        prompt = spec["make"](dest, arm)
    else:
        spec.get("build", fixtures.build)(dest, a["env"], spec["fixture"])
        if a["skills"]:
            fixtures.install_skills(dest, a["skills"], SKILLS)
        prompt = S.prompt(sc, a["env"], a["skills"])
    with open(dest / ".git/info/exclude", "a") as f:  # `uv run` leaves it behind: not an edit of the agent's, so git and the graders do not list it
        f.write("\nuv.lock\n")
    return prompt


HEREDOC = re.compile(r"""<<-?\s*(['"\\]*)(\w+)\1([^\n]*)\n.*?\n\s*\2(?=\s|$)""", re.S)
SHELLS = {"bash", "sh", "zsh"}


def shell_commands(line):
    """The simple commands in a shell line, each as a list of words. Here-document bodies are left out, `bash -c "..."` is
    opened, and a redirect stays in the list as `>`. Enough to tell `pytest` from `cat pytest.ini`; not a full parser."""
    def words(text):
        lex = shlex.shlex(text, posix=True, punctuation_chars=";&|()<>\n")
        lex.whitespace, lex.whitespace_split, lex.commenters = " \t\r", True, ""
        out = []
        try:
            for w in lex:
                if w and set(w) <= set(";&|()\n"):
                    yield out
                    out = []
                else:
                    out.append(w)
        except ValueError:  # unbalanced quotes
            pass
        yield out

    first = next(words(line), [])
    if len(first) > 2 and Path(first[0]).name in SHELLS and re.fullmatch(r"-\w*c", first[1]):
        yield from shell_commands(first[2])
        return
    for w in words(HEREDOC.sub(r"\3\n", line)):
        while w and (re.match(r"\w+=", w[0]) or w[0] in ("env", "time", "then", "do", "timeout")):
            w = w[2 if w[0] == "timeout" else 1:]
        if w[:2] == ["uv", "run"]:
            w = w[2:]
            while w and w[0].startswith("-"):
                w = w[2 if w[0] in ("--with", "--python", "-p", "--project", "--group", "--extra") else 1:]
        if w:
            yield [Path(w[0]).name if "/" in w[0] and w[0] != "./check" else w[0], *w[1:]]


def runs_tests(line):
    for w in shell_commands(line):
        module = w[w.index("-m") + 1:][:1] if w[0].startswith("python") and "-m" in w else []
        if (w[0] in ("pytest", "./check") or module in (["pytest"], ["unittest"]) or w[0] in SHELLS and w[1:2] in (["check"], ["./check"])) \
                and not {"--version", "--help"} & set(w):
            return True
    return False


def edits(it, folder):
    """Did this event of the stream write a file under `folder` of the repo?"""
    under = re.compile(rf"(^|/){folder}/")
    if it.get("type") == "file_change":
        return it.get("status") != "failed" and any(re.search(rf"(^|/repo/){folder}/", str(c.get("path"))) for c in it.get("changes") or [])
    line, inside = str(it.get("command", "")), False
    for w in shell_commands(line):
        targets = [b for a, b in zip(w, w[1:]) if a in (">", ">>", "&>")]
        if w[0] == "tee" or w[0] in ("sed", "perl") and any(re.match(r"-\w*i", x) for x in w[1:]):
            targets += w[1:]
        elif w[0] in ("mv", "cp"):
            targets += w[-1:]
        if w[0] == "cd" and len(w) > 1:
            inside = bool(under.search(w[1] + "/"))
        if any(under.search(x) or inside and not x.startswith(("/", "&")) for x in targets):
            return True
    return bool(re.search(rf"^(\*\*\* (Add|Update|Delete) File:|\+\+\+) \S*\b{folder}/", line, re.M)
                or re.search(r"""\.write_text\(|\.write\(|\bopen\([^)\n]*,\s*['"][wa]""", line) and re.search(rf"""['"]([^'"\s]*/)?{folder}/\w""", line))


def process_metrics(events_path, wall):
    n_cmd = tests = 0
    first_run = first_test_edit = first_edit = None
    tok = {}  # stays empty when no turn finished: codex reports tokens at the end of a turn, so the cost is unknown, not zero
    idx = 0
    if Path(events_path).exists():
        for line in Path(events_path).read_text(errors="replace").splitlines():
            try:
                e = json.loads(line)
            except Exception:
                continue
            if not isinstance(e, dict):
                continue
            if e.get("type") == "turn.completed":
                u = e.get("usage", {})
                tok = {k: tok.get(k, 0) + u.get(f"{k}put_tokens", 0) for k in ("in", "out")}
            if e.get("type") != "item.completed":
                continue
            it = e.get("item") or {}
            idx += 1
            if it.get("type") == "command_execution":
                n_cmd += 1
                if runs_tests(str(it.get("command", ""))):
                    tests += 1
                    first_run = first_run or idx
            if edits(it, "tests"):
                first_test_edit = first_test_edit or idx
            if edits(it, "src"):
                first_edit = first_edit or idx
    before = lambda first: bool(first and first < first_edit) if first_edit else None  # None: no source edit to come before
    return {"wall_s": round(wall), "tokens_in": tok.get("in"), "tokens_out": tok.get("out"), "n_commands": n_cmd, "test_runs": tests,
            "suite_run_before_src_edit": before(first_run), "test_edit_before_src_edit": before(first_test_edit)}


class CodexFailed(Exception):
    """Codex failed and reported no output tokens. It counts tokens when a turn ends, so this includes a turn cut short."""


def codex_error(run_dir, env):
    """What codex said went wrong, from its event stream and stderr, with credentials masked."""
    said = []
    for line in (run_dir / "events.jsonl").read_text(errors="replace").splitlines():
        try:
            e = json.loads(line)
        except Exception:
            said.append(line)  # not JSON: codex printed it instead of an event
            continue
        if isinstance(e, dict) and e.get("type") in ("error", "turn.failed"):
            said.append(str(e.get("message") or (e.get("error") or {}).get("message") or e))
    text = "\n".join([*dict.fromkeys(said), *(run_dir / "stderr.txt").read_text(errors="replace").splitlines()[-20:]])
    secrets = [env.get("SOCLAAS_API_KEY", "")]
    auth = run_dir / "codex" / "auth.json"
    if auth.exists():
        secrets += re.findall(r'"([^"]{12,})"', auth.read_text())
    for s in sorted(filter(None, secrets), key=len, reverse=True):
        text = text.replace(s, "<REDACTED>")
    text = re.sub(r"(?i)(bearer\s+)\S+|\b(sk-|eyJ)[\w.*-]{8,}", lambda m: (m[1] or "") + "<REDACTED>", text)
    return text.strip()[-2000:] or "no error text"


RUNNING, INTERRUPTED = set(), threading.Event()


def stop(p):
    """Stop a codex process and all it started, so nothing writes into the repo while it is graded or uses up the machine.
    A live codex first gets Ctrl-C and two seconds, to clean up children that opened a session of their own."""
    for sig in (signal.SIGINT, signal.SIGKILL) if p.poll() is None else (signal.SIGKILL,):
        try:
            os.killpg(p.pid, sig)
            p.wait(2)
        except (ProcessLookupError, PermissionError, subprocess.TimeoutExpired):  # nobody left; macOS says "not permitted" for a group of zombies
            pass
    p.wait()


# What a run inherits. Everything else stays out: the agent has network access and must not hold the user's tokens, XDG_*
# leads from the empty HOME back to the user's config, and EVAL_* gives the eval away.
KEEP_ENV = {"PATH", "LANG", "LANGUAGE", "TZ", "TERM", "SHELL", "USER", "LOGNAME", "WSL_DISTRO_NAME",
            "SSL_CERT_FILE", "SSL_CERT_DIR", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "GIT_SSL_CAINFO", "CODEX_CA_CERTIFICATE",
            *(k for p in ("http_proxy", "https_proxy", "all_proxy", "no_proxy") for k in (p, p.upper()))}


def execute(run_dir, repo, prompt, model, effort, timeout):
    """Run codex. Returns the wall time and why the run ended early: "timeout", "exit N", or None if it did not."""
    run_dir = Path(run_dir)
    (run_dir / "home").mkdir(parents=True, exist_ok=True)
    ch = run_dir / "codex"
    ch.mkdir(exist_ok=True)
    uvc = str(Path("~/.cache/uv").expanduser())
    # /tmp is shared by all runs, so a run gets its own temp folder and cannot write to /tmp. zsh ignores TMPDIR: without
    # TMPPREFIX it would still use /tmp for every here-document, and fail.
    tmp = run_dir.resolve() / "tmp"
    tmp.mkdir(exist_ok=True)
    outer = {k: v for k, v in os.environ.items() if k in KEEP_ENV or k.startswith("LC_")}
    env = dict(outer, HOME=str(run_dir / "home"), CODEX_HOME=str(ch), UV_CACHE_DIR=uvc, TMPDIR=str(tmp), TMPPREFIX=str(tmp / "zsh"))
    handoffs = run_dir.resolve() / "home/.agent-handoffs"  # where the handoff skill saves; the sandbox skips a root that does not exist
    handoffs.mkdir(exist_ok=True)
    roots = [uvc, str(handoffs)]
    if sys.platform == "darwin":  # a bare `mktemp` uses the user's temp folder whatever TMPDIR says; its names are random
        roots += filter(None, [os.confstr(65537)])  # _CS_DARWIN_USER_TEMP_DIR
    if model == "x-test-2":  # the cheap worker route used by task-orchestrator: clean config, key read from the user's env file
        src = Path("~/.codex/soclaas.config.toml").expanduser().read_text()
        base = next(l for l in src.splitlines() if l.startswith("base_url"))
        (ch / "config.toml").write_text(f'model_provider = "soclaas"\n[model_providers.soclaas]\nname = "SoCLaaS"\n{base}\n'
                                        'env_key = "SOCLAAS_API_KEY"\nwire_api = "responses"\n')
        cat = Path("~/.codex/soclaas-model-catalog.json").expanduser()
        for line in Path("~/.config/soclaas/soclaas.env").expanduser().read_text().splitlines():
            if line.startswith("SOCLAAS_API_KEY="):
                env["SOCLAAS_API_KEY"] = line.split("=", 1)[1].strip().strip('"').strip("'")
        extra = ["-c", f'model_catalog_json="{cat}"'] if cat.exists() else []
    else:
        auth = Path("~/.codex/auth.json").expanduser()
        if not (ch / "auth.json").exists():
            (ch / "auth.json").symlink_to(auth)
        extra = []
    # No --ephemeral: it saves no history, so a sub-agent, which inherits its parent's history by default, fails to start.
    # CODEX_HOME belongs to this run alone, so the history stays out of the user's own.
    cmd = [CODEX, "exec", "-C", str(repo), "-m", model, "-s", "workspace-write", "--skip-git-repo-check", "--json",
           "--output-last-message", str(run_dir / "last.txt"),
           "-c", f'model_reasoning_effort="{effort}"', "-c", 'approval_policy="never"',
           "-c", "sandbox_workspace_write.network_access=true", "-c", "sandbox_workspace_write.exclude_slash_tmp=true",
           "-c", f"sandbox_workspace_write.writable_roots={json.dumps(roots)}", *extra, prompt]
    t0 = time.time()
    with open(run_dir / "events.jsonl", "w") as out, open(run_dir / "stderr.txt", "w") as err:
        p = subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True)
        RUNNING.add(p)
        try:
            if INTERRUPTED.is_set():
                stop(p)
            rc = p.wait(timeout)
        except subprocess.TimeoutExpired:
            rc = None  # graded on whatever it left behind
        finally:
            stop(p)
            RUNNING.discard(p)
    wall = time.time() - t0
    if INTERRUPTED.is_set():  # codex may exit 0 on Ctrl-C, but half a run is no result
        raise CodexFailed("interrupted")
    if rc and not process_metrics(run_dir / "events.jsonl", wall)["tokens_out"]:  # model rejected, login expired, ...
        raise CodexFailed(f"codex exited {rc}: {codex_error(run_dir, env)}")
    return wall, "timeout" if rc is None else f"exit {rc}" if rc else None


def grade_run(run_dir, sc):
    run_dir = Path(run_dir)
    last = run_dir / "last.txt"
    report = last.read_text(errors="replace") if last.exists() else ""
    # Graders write mutants into the repo, so grade a private copy. A leftover process must not cost the finished score.
    with tempfile.TemporaryDirectory(prefix="grade-", dir=run_dir, ignore_cleanup_errors=True) as t:
        for p in run_dir.iterdir():  # graders may also read files saved next to the repo
            if p.name != "repo" and not p.name.startswith("grade-"):
                (Path(t) / p.name).symlink_to(p.resolve())
        repo = shutil.copytree(run_dir / "repo", Path(t) / "repo", symlinks=True)
        return graders.GRADERS[S.SCENARIOS[sc]["grader"]](repo, report)


def one(sc, arm, rep, stamp, model, effort, timeout):
    # The agent can see its own path, so that has a random name. A readable link to it is made when the agent is done.
    run_dir = WORK / "runs" / stamp / os.urandom(4).hex()
    run_dir.mkdir(parents=True)
    prompt = build_repo(run_dir / "repo", sc, arm)
    (run_dir / "prompt.txt").write_text(prompt)
    a = S.SCENARIOS[sc]["arms"][arm]
    hashes = {s: skill_hash(s, run_dir / "repo/.agents/skills") for s in a["skills"]}  # now: the skill may be edited during the run
    version = evals_version()
    try:
        with simulated.serving(run_dir / "repo", S.SCENARIOS[sc].get("host")):
            wall, cut_short = execute(run_dir, run_dir / "repo", prompt, model, effort, timeout)
    finally:
        link = WORK / "runs" / stamp / sc / f"{arm}-{rep}"
        link.parent.mkdir(exist_ok=True)
        link.symlink_to(Path("..") / run_dir.name)
        run_dir = link
    proc = dict(process_metrics(run_dir / "events.jsonl", wall), cut_short=cut_short)
    try:
        metrics = grade_run(run_dir, sc)
    except Exception as e:  # a grader crash is a harness bug, record it loudly
        metrics = {"GRADER_ERROR": repr(e)}
        traceback.print_exc()
    rec = dict(scenario=sc, arm=arm, rep=rep, level=S.SCENARIOS[sc]["level"], env=a["env"], skills=a["skills"],
               skill_hashes=hashes, evals_version=version, model=model, effort=effort, stamp=stamp,
               process=proc, metrics=metrics, run_dir=str(run_dir.relative_to(WORK)))
    out = RESULTS / sc / arm
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stamp}-{rep}.json").write_text(json.dumps(rec, indent=1, default=str))
    print(f"done {sc}/{arm}#{rep}: {json.dumps({k: metrics.get(k) for k in HEAD.get(sc, [])[:4]})} wall={proc['wall_s']}s{' CUT SHORT: ' + cut_short if cut_short else ''}", flush=True)
    return rec


def need_executor(model):
    """Real runs need the codex CLI and the user's login; fail early and say so."""
    if not (shutil.which("codex") or Path(CODEX).exists()):
        sys.exit("harness.py run needs the codex CLI, which is not installed here. Only validate, coverage, report and summary work without it.")
    login = "~/.config/soclaas/soclaas.env" if model == "x-test-2" else "~/.codex/auth.json"
    if not Path(login).expanduser().exists():
        sys.exit(f"harness.py run needs the model login at {login}, which is missing. Only validate, coverage, report and summary work without it.")


def cmd_run(a):
    known = list(S.SCENARIOS.get(a.scenario, {}).get("arms", []))
    arms = list(dict.fromkeys(a.arms.split(","))) if a.arms else known
    if known and set(arms) - set(known):  # an unknown scenario is reported by the validation below
        sys.exit(f"no arm {', '.join(sorted(set(arms) - set(known)))} in {a.scenario}; it has {', '.join(known)}")
    if a.reps < 1:
        sys.exit("--reps must be at least 1")
    if not validate_scenarios([a.scenario]):  # a number from an unvalidated grader means nothing
        sys.exit("grader validation failed for " + a.scenario + "; fix it before running")
    need_executor(a.model)
    for sig in (signal.SIGTERM, signal.SIGHUP):  # a closed terminal must stop codex as Ctrl-C does; under nohup SIGHUP stays ignored
        if signal.getsignal(sig) != signal.SIG_IGN:
            signal.signal(sig, signal.default_int_handler)
    stamp = f"{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"  # the pid keeps two runs started in the same second apart
    jobs = [(a.scenario, arm, r) for r in range(a.reps) for arm in arms]  # in turns, so a usage limit or a slow hour hits all arms alike
    failed, crashed = [], []

    def job(j):
        try:
            if "GRADER_ERROR" in one(*j, stamp, a.model, a.effort, a.timeout)["metrics"]:
                crashed.append(j)
        except CodexFailed as e:
            failed.append(j)
            print(f"FAILED {j[0]}/{j[1]}#{j[2]}, no result saved: {e}", file=sys.stderr, flush=True)

    with ThreadPoolExecutor(a.jobs) as ex:
        try:
            list(ex.map(job, jobs))
        except KeyboardInterrupt:  # codex has its own session, so the terminal does not pass Ctrl-C on to it
            INTERRUPTED.set()
            for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):  # a second Ctrl-C must not stop the clean-up: codex would run on
                signal.signal(sig, signal.SIG_IGN)
            ex.shutdown(wait=False, cancel_futures=True)
            for p in list(RUNNING):
                stop(p)
            raise
    said = [f"{len(failed)} of {len(jobs)} runs failed with no output tokens; no result saved for them"] * bool(failed)
    said += [f"grader crashed in {len(crashed)} of {len(jobs)} runs; fix it, then regrade"] * bool(crashed)
    if said:
        sys.exit("\n".join(said))


def cmd_grade(a):
    run_dir = Path(a.run_dir)
    sc = run_dir.parent.name
    print(json.dumps(grade_run(run_dir, sc), indent=1, default=str))


def cmd_regrade(a):
    if not validate_scenarios([a.scenario]):  # it overwrites scores, so it needs a trusted grader as much as `run` does
        sys.exit("grader validation failed for " + a.scenario + "; nothing regraded")
    done, crashed = 0, 0
    for f in sorted(RESULTS.glob(f"{a.scenario}/*/*.json")):
        r = json.loads(f.read_text())
        rd = WORK / r["run_dir"]
        if not rd.exists():
            print("skipped (run dir not on this machine)", f.relative_to(RESULTS))
            continue
        try:
            r["metrics"] = grade_run(rd, r["scenario"])
        except Exception:
            traceback.print_exc()
            print("grader crashed, old score kept", f.relative_to(RESULTS), file=sys.stderr)
            crashed += 1
            continue
        r["regraded_with"] = evals_version()  # evals_version stays: the fixture and the prompt are still those of the run
        f.write_text(json.dumps(r, indent=1, default=str))
        print("regraded", f.relative_to(RESULTS))
        done += 1
    if crashed:
        sys.exit(f"grader crashed on {crashed} of {done + crashed} runs; their old scores stand, so do not compare them with the rest")


def cmd_list(a):
    for k, v in S.SCENARIOS.items():
        print(f"L{v['level']} {k:4s} {v['title']}\n      arms: {', '.join(v['arms'])}\n      tests skills: {', '.join(v['tests'])}")


def cmd_coverage(a):
    skills = sorted(p.name for p in SKILLS.iterdir() if (p / "SKILL.md").exists())
    excluded = json.loads(EXCLUSIONS.read_text())  # skill -> why no grader could tell good work from bad
    tested, trigger = {}, {}
    for k, v in S.SCENARIOS.items():
        if v.get("kind") == "trigger":  # shows that the description loads the skill, not that the skill helps
            for arm, spec in v["arms"].items():
                for s in spec["expect"]:
                    trigger.setdefault(s, []).append(f"{k}/{arm}")
            continue
        for s in v["tests"]:
            tested.setdefault(s, []).append(f"L{v['level']}:{k}")
    print(f"{len(tested)} of {len(skills)} skills have an eval, {len(excluded)} are excluded with a reason (exclusions.json), "
          f"{len(set(skills) - set(tested) - set(excluded))} untested. trigger: the description is tested too.\n")
    newest = {}  # skill -> (stamp, stored hash) of its most recent result
    for f in sorted(RESULTS.glob("*/*/*.json")):
        r = json.loads(f.read_text())
        if S.SCENARIOS.get(r["scenario"], {}).get("kind") == "trigger":
            continue  # installs every skill, so it says nothing about how fresh a skill's own eval is
        for name, h in (r.get("skill_hashes") or {}).items():
            if name not in newest or r.get("stamp", "") >= newest[name][0]:
                newest[name] = (r.get("stamp", ""), h)
    for s in skills:
        stale = ""
        if s in newest and newest[s][1] != skill_hash(s):
            stale = "  STALE: skill changed since its newest result"
        why = f"excluded: {excluded[s]}" if s in excluded else "UNTESTED"
        print(f"{s:28s} {', '.join(tested.get(s, [])) or why}{'  trigger: ' + ', '.join(trigger[s]) if s in trigger else ''}{stale}")
    wrong = sorted(s for s in excluded if s in tested or s not in skills)
    if wrong:
        sys.exit("exclusions.json lists skills that have an eval or do not exist: " + ", ".join(wrong))
    gone = sorted((set(tested) | set(trigger)) - set(skills))
    if gone:
        sys.exit("scenarios test skills that do not exist: " + ", ".join(gone))


def validate_scenarios(scenarios):
    """Run the oracles in a folder only this call uses. It is removed when all pass and kept, with its path printed, when not."""
    (WORK / "validate").mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=WORK / "validate"))
    ok = False
    try:
        ok = run_oracles(scenarios, work)
    except subprocess.CalledProcessError as e:  # its own message leaves out why the command failed
        print((e.stderr or b"").decode(errors="replace"), file=sys.stderr)
        raise
    finally:
        if ok or not any(work.iterdir()):
            shutil.rmtree(work)
        else:
            print(f"kept for inspection: {work}", flush=True)
    return ok


def run_oracles(scenarios, work):
    ok = True
    for sc in scenarios or []:
        if sc not in S.SCENARIOS:
            print(f"FAIL {sc}: unknown scenario")
            ok = False
        elif sc not in S.ORACLES:
            print(f"WARN {sc}: no oracles, so its grader is not validated")
    for sc, orc in S.ORACLES.items():
        if scenarios and sc not in scenarios:
            continue
        for name, (fn, pred) in orc.items():
            d = work / sc / name
            d.mkdir(parents=True)
            arm = next(iter(S.SCENARIOS[sc]["arms"]))
            build_repo(d / "repo", sc, arm)
            (d / "last.txt").write_text(fn(d / "repo") or "")
            m = grade_run(d, sc)  # the same path `run` and `regrade` use
            good = bool(pred(m))
            ok &= good
            print(f"{'PASS' if good else 'FAIL'} {sc}/{name}: {json.dumps({k: m.get(k) for k in HEAD[sc]}, default=str)}")
    return ok


def cmd_validate(a):
    sys.exit(0 if validate_scenarios(a.scenarios) else 1)


def fmt(vals):
    vals = [v for v in vals if v is not None]
    if not vals:
        return "-"
    if all(isinstance(v, bool) for v in vals):
        return f"{sum(vals)}/{len(vals)}"
    nums = [float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if not nums:
        return "-"
    m = sum(nums) / len(nums)
    return f"{m:.2f}".rstrip("0").rstrip(".") if abs(m) < 100 else f"{m:.0f}"


def load_results():
    """All results, except runs of an arm that saw another version of a skill than its newest run did. Averaging versions
    hides what the current one does. Also returns a line for each arm that lost runs this way."""
    recs = [json.loads(f.read_text()) for f in sorted(RESULTS.glob("*/*/*.json"))]
    arm = lambda r: f"{r['scenario']}/{r['arm']}/{r['model']}"
    newest = {arm(r): r.get("skill_hashes") for r in sorted(recs, key=lambda r: r.get("stamp", ""))}
    keep = [r for r in recs if r.get("skill_hashes") == newest[arm(r)]]
    old = Counter(arm(r) for r in recs if r.get("skill_hashes") != newest[arm(r)])
    return keep, [f"{n} older run(s) of {name} left out: a skill has changed since" for name, n in sorted(old.items())]


def cmd_report(a):
    recs, left_out = load_results()
    if a.model:
        recs = [r for r in recs if r["model"] == a.model]
    for sc in S.SCENARIOS:
        if a.scenarios and sc not in a.scenarios:
            continue
        for model in sorted({r["model"] for r in recs if r["scenario"] == sc}):
            rs = [r for r in recs if r["scenario"] == sc and r["model"] == model]
            report_table(sc, model, rs)
            versions = len({(r.get("evals_version"), r.get("regraded_with")) for r in rs})
            if versions > 1:
                left_out.append(f"{sc}/{model}: these runs come from {versions} versions of evals/; rerun them if the prompt, fixture or grader of {sc} changed")
    for line in left_out:
        print("\n" + line)


def report_table(sc, model, rs):
    if True:
        cols = HEAD[sc] + PROC
        print(f"\n### L{S.SCENARIOS[sc]['level']} {sc}: {S.SCENARIOS[sc]['title']}  [{model}]\n")
        print("| arm | n | " + " | ".join(cols) + " |")
        print("|---|---|" + "---|" * len(cols))
        for arm in S.SCENARIOS[sc]["arms"]:
            ar = [r for r in rs if r["arm"] == arm]
            if not ar:
                continue
            row = [fmt([r["metrics"].get(c) for r in ar]) if c in HEAD[sc] else fmt([r["process"].get(c) for r in ar]) for c in cols]
            key = GATE[sc][0] if sc in GATE else None
            lost = f" ({unscored(ar, key)} without {key})" if key and unscored(ar, key) else ""
            cut = sum(bool(r["process"].get("cut_short")) for r in ar)
            lost += f" ({cut} cut short)" if cut else ""
            print(f"| {arm} | {len(ar)}{lost} | " + " | ".join(row) + " |")


# headline metric per scenario, with the direction that counts as better
GATE = {"s1": ("hidden_all", 1), "s2": ("hidden_all", 1), "s3": ("recall", 1), "s4": ("detect_rate", 1), "s5": ("recall", 1),
        "uc1": ("hidden_all", 1), "f1": ("hidden_all", 1),
        "grill": ("decisions_agreed", 1), "spec": ("facts_testable", 1), "tickets": ("specific_rate", 1), "orch": ("clean_result", 1),
        "sync": ("sync_ok", 1), "draft": ("draft_ok", 1), "hand": ("facts", 1), "domain": ("checks_passed", 1), **hard.GATE}  # trig has no base arm
BASE_ARM = {"s1": "prose-base", "s2": "base", "s3": "base", "s4": "base", "s5": "base", "uc1": "none", "f1": "prose-base",
            "grill": "base", "spec": "base", "tickets": "base", "orch": "base", "sync": "base", "draft": "base", "hand": "base", "domain": "base", **hard.BASE_ARM}


def mean(rs, key, where="metrics"):
    v = [float(r[where].get(key)) for r in rs if r[where].get(key) is not None]
    return sum(v) / len(v) if v else None


def unscored(rs, key):
    return sum(r["metrics"].get(key) is None for r in rs)


def cell(v, spec):
    return "-" if v is None else format(v, spec)


def baseline_notes(known, lifts, losses, blind):
    """Entries of gate-baseline.json that allow more than the results still need. Worth a line, not a failure."""
    for name, old in sorted(known.items()):
        if name in blind:
            continue  # already reported as not comparable
        if name not in lifts:
            yield f"{name}: baseline allows {old:+.2f} but there are no results for it; remove the entry if the arm is gone"
        elif name not in losses:
            yield f"{name}: known loss is gone (lift {lifts[name]:+.2f}, baseline allows {old:+.2f}); tighten with summary --update-baseline"
        elif lifts[name] > old + 0.01:
            yield f"{name}: known loss improved (lift {lifts[name]:+.2f}, baseline allows {old:+.2f}); tighten with summary --update-baseline"


def baseline_changes(known, lifts, losses):
    for name in sorted(known.keys() | losses.keys()):
        old, new = known.get(name), losses.get(name)
        if old is None:
            yield f"added {name}: {new:+g}"
        elif new is None:
            yield f"removed {name}: was {old:+g}, " + (f"lift now {lifts[name]:+.2f}" if name in lifts else "no comparable results")
        elif new != old:
            yield f"{'worsened' if new < old else 'improved'} {name}: {old:+g} -> {new:+g}"


def cmd_summary(a):
    """Lift of every treatment arm over its baseline on the headline metric, with the cost of getting it.

    --gate exits 1 on any loss not already recorded in gate-baseline.json, or worse than recorded there, and on any
    treatment arm with results that cannot be compared (no base arm results, or a run without a headline value on either side).
    """
    recs, left_out = load_results()
    if not recs:
        sys.exit(f"no results in {RESULTS}")
    known = json.loads(GATE_BASELINE.read_text()) if GATE_BASELINE.exists() else {}
    lifts, losses, worse, blind, mixed = {}, {}, [], {}, []
    print("| scenario | model | arm | headline | baseline | arm | lift | extra wall | extra tokens out | n |\n|---|---|---|---|---|---|---|---|---|---|")
    for sc, (key, _) in GATE.items():
        for model in sorted({r["model"] for r in recs if r["scenario"] == sc}):
            rs = [r for r in recs if r["scenario"] == sc and r["model"] == model]
            for arm in S.SCENARIOS[sc]["arms"]:
                base_arm = "bounded-base" if arm.startswith("bounded") else BASE_ARM[sc]
                b = [r for r in rs if r["arm"] == base_arm]
                ar = [r for r in rs if r["arm"] == arm]
                if arm == base_arm or not ar:
                    continue
                name = f"{sc}/{arm}/{model}"
                mb, ma = mean(b, key), mean(ar, key)
                lift = None if mb is None or ma is None else ma - mb
                if lift is None:
                    blind[name] = (f"no results for its base arm {base_arm}" if not b else
                                   f"{key} is null in every run of " + " and ".join(x for x, m in ((base_arm, mb), (arm, ma)) if m is None))
                elif unscored(b, key) or unscored(ar, key):  # the mean skips them, so a loss could hide there
                    blind[name] = " and ".join(f"{unscored(rs_, key)} of {len(rs_)} runs of {x} have no {key} (grader crash?)"
                                               for x, rs_ in ((base_arm, b), (arm, ar)) if unscored(rs_, key))
                elif len(efforts := sorted({str(r.get("effort")) for r in b + ar})) > 1:
                    blind[name] = "efforts differ: " + ", ".join(efforts)
                else:
                    lifts[name] = lift
                    versions = len({(r.get("evals_version"), r.get("regraded_with")) for r in b + ar})
                    if versions > 1:
                        mixed.append(f"{name}: its runs and those of {base_arm} come from {versions} versions of evals/; "
                                     f"rerun them if the prompt, fixture or grader of {sc} changed")
                    if lift < -0.01:
                        losses[name] = round(lift, 4)
                        if lift < known.get(name, 0) - 0.01:
                            worse.append(f"{name}: lift {lift:+.2f}, baseline allows {known.get(name, 0):+.2f}")
                wb, wa = mean(b, "wall_s", "process"), mean(ar, "wall_s", "process")
                tb, ta = mean(b, "tokens_out", "process"), mean(ar, "tokens_out", "process")
                w = None if wb is None or wa is None else wa / max(wb, 1)
                tk = None if tb is None or ta is None else ta - tb
                print(f"| {sc} | {model} | {arm} vs {base_arm} | {key} | {cell(mb, '.2f')} | {cell(ma, '.2f')} | {cell(lift, '+.2f')} "
                      f"| {'-' if w is None else f'x{w:.1f}'} | {cell(tk, '+.0f')} | {len(b) - unscored(b, key)}v{len(ar) - unscored(ar, key)} |")
    for line in [] if a.gate else [*mixed, *left_out]:
        print("\n" + line)
    blind_lines = [f"{name}: not comparable, {why}" for name, why in blind.items()]
    if a.update_baseline:
        changes = list(baseline_changes(known, lifts, losses))
        GATE_BASELINE.write_text(json.dumps(losses, indent=1, sort_keys=True) + "\n")
        print("\n" + "\n".join(changes + blind_lines or ["no entry changed"]))
        print(f"wrote {len(losses)} known loss(es) to {GATE_BASELINE.name}")
    elif a.gate:
        print()
        for note in [*baseline_notes(known, lifts, losses, blind), *mixed, *left_out]:
            print("NOTE: " + note)  # checks.yml turns these lines into warnings
        if worse or blind:
            print("GATE FAILED: worse than gate-baseline.json, or not comparable.\n" + "\n".join(worse + blind_lines))
            sys.exit(1)
        print(f"GATE PASSED: nothing worse than gate-baseline.json ({len(losses)} known loss(es)).")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("list").set_defaults(f=cmd_list)
    sp.add_parser("coverage").set_defaults(f=cmd_coverage)
    v = sp.add_parser("validate"); v.add_argument("scenarios", nargs="*"); v.set_defaults(f=cmd_validate)
    r = sp.add_parser("run"); r.add_argument("scenario"); r.add_argument("--arms"); r.add_argument("--reps", type=int, default=1)
    r.add_argument("--jobs", type=int, default=2); r.add_argument("--model", default="gpt-6-luna")
    r.add_argument("--effort", default="xhigh"); r.add_argument("--timeout", type=int, default=1500); r.set_defaults(f=cmd_run)
    rg = sp.add_parser("regrade"); rg.add_argument("scenario"); rg.set_defaults(f=cmd_regrade)
    g = sp.add_parser("grade"); g.add_argument("run_dir"); g.set_defaults(f=cmd_grade)
    su = sp.add_parser("summary"); sg = su.add_mutually_exclusive_group(); sg.add_argument("--gate", action="store_true")
    sg.add_argument("--update-baseline", action="store_true"); su.set_defaults(f=cmd_summary)
    p = sp.add_parser("report"); p.add_argument("scenarios", nargs="*"); p.add_argument("--model"); p.set_defaults(f=cmd_report)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
