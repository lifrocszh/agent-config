"""Tests of harness.py itself: the gate, the report, the process metrics and how a run is set up.

  cd evals && .venv/bin/python -m pytest -q test_harness.py

Results here are made up and live in a temp dir. Runs use a stub in place of the codex CLI, like test_simulated.py.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import harness
from test_simulated import start

SCORED = {"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}}


def rec(arm, n, recall, stamp="20270101-000000-1", **more):
    """n made-up results of one arm of s3. `recall` None means the grader crashed."""
    m = {"GRADER_ERROR": "KeyError('x')"} if recall is None else {"recall": recall}
    return [dict(dict(scenario="s3", arm=arm, rep=i, skills=[], skill_hashes={}, model="m", effort="xhigh", stamp=stamp,
                      process={"wall_s": 10, "tokens_out": 100}, metrics=m), **more) for i in range(n)]


def cli(tmp_path, recs, *cmd):
    for i, r in enumerate(recs):
        p = tmp_path / "results" / r["scenario"] / r["arm"] / f"{r['stamp']}-{i}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(r))
    r = subprocess.run([sys.executable, harness.__file__, *cmd], capture_output=True, text=True,
                       env=dict(os.environ, EVAL_RESULTS=str(tmp_path / "results"), EVAL_WORK=str(tmp_path / "work")))
    return r.returncode, r.stdout + r.stderr


def gate(tmp_path, *groups):
    return cli(tmp_path, sum(groups, []), "summary", "--gate")


# ---------------- runs without a score ----------------
def test_a_crashed_grader_does_not_vanish_from_the_average(tmp_path):
    code, out = gate(tmp_path, rec("base", 3, 1.0), rec("skill", 1, 1.0), rec("skill", 2, None))
    assert code == 1 and "s3/skill/m: not comparable" in out and "2 of 3 runs of skill" in out, out
    assert "3 (2 without recall)" in cli(tmp_path, [], "report", "s3")[1]
    code, out = gate(tmp_path / "base", rec("base", 1, 0.5), rec("base", 2, None), rec("skill", 3, 1.0))
    assert code == 1 and "2 of 3 runs of base" in out, out


@pytest.fixture
def fake_run(tmp_path, monkeypatch):
    """`cmd_run` in this process, with `agent(run_dir, repo, prompt)` in place of codex and no oracles. Returns the results."""
    monkeypatch.setattr(harness, "WORK", tmp_path / "work")
    monkeypatch.setattr(harness, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(harness, "validate_scenarios", lambda scenarios: True)
    monkeypatch.setattr(harness, "need_executor", lambda model: None)

    def go(scenario, arms=None, agent=lambda *a: None, reps=1, jobs=1):
        def execute(run_dir, repo, prompt, *_):
            agent(run_dir, repo, prompt)
            return 1.0, None

        monkeypatch.setattr(harness, "execute", execute)
        harness.cmd_run(argparse.Namespace(scenario=scenario, arms=arms, reps=reps, jobs=jobs, model="stub", effort="none", timeout=9))
        return [json.loads(p.read_text()) for p in (tmp_path / "results").glob("*/*/*.json")]
    return go


def test_run_says_so_when_a_grader_crashes(fake_run, monkeypatch, capsys):
    def crash(repo, report):
        raise KeyError("boom")

    monkeypatch.setitem(harness.graders.GRADERS, "s5", crash)
    with pytest.raises(SystemExit) as e:
        fake_run("s5", "base")
    assert "grader crashed in 1 of 1" in str(e.value.code)
    assert "in crash" in capsys.readouterr().err  # where, not only what


# ---------------- what may be averaged ----------------
def test_runs_of_an_older_skill_do_not_hide_a_loss(tmp_path):
    old, new = dict(skill_hashes={"blast-radius": "old"}), dict(skill_hashes={"blast-radius": "new"}, stamp="20270201-000000-1")
    code, out = gate(tmp_path, rec("base", 5, 0.8), rec("skill", 5, 1.0, **old), rec("skill", 5, 0.6, **new))
    assert code == 1 and "| 0.80 | 0.60 | -0.20 |" in out and "5v5" in out, out
    assert "NOTE: 5 older run(s) of s3/skill/m left out" in out  # a pull request shows only the notes
    assert "| skill | 5 | 0.6 |" in cli(tmp_path, [], "report", "s3")[1]


def test_two_efforts_are_not_compared(tmp_path):
    code, out = gate(tmp_path, rec("base", 3, 0.5, effort="low"), rec("skill", 3, 0.6))
    assert code == 1 and "s3/skill/m: not comparable, efforts differ: low, xhigh" in out, out


# ---------------- how a run is set up ----------------
def test_a_result_records_the_skill_the_run_saw(fake_run, tmp_path, monkeypatch):
    """Someone edits the skill while a run is going. The result must not claim the new version."""
    skills = tmp_path / "skills"
    (skills / "code-review").mkdir(parents=True)
    (skills / "code-review/SKILL.md").write_text("old")
    monkeypatch.setattr(harness, "SKILLS", skills)
    before = harness.skill_hash("code-review")
    [r] = fake_run("s5", "skill", lambda *_: (skills / "code-review/SKILL.md").write_text("new"))
    assert r["skill_hashes"] == {"code-review": before} != {"code-review": harness.skill_hash("code-review")}


def test_every_treatment_arm_finds_its_skills_in_the_repo(tmp_path):
    for sc, spec in harness.S.SCENARIOS.items():
        arm = list(spec["arms"])[-1]
        harness.build_repo(tmp_path / sc / "repo", sc, arm)
        for s in spec["arms"][arm]["skills"]:
            assert (tmp_path / sc / "repo/.agents/skills" / s / "SKILL.md").exists(), (sc, arm, s)


def test_the_gate_points_out_runs_from_two_versions_of_the_evals(tmp_path):
    """A changed grader or fixture between the baseline runs and the skill runs looks like a lift or a loss."""
    code, out = gate(tmp_path, rec("base", 3, 0.5, evals_version="a"), rec("skill", 3, 0.9, evals_version="b"))
    assert code == 0 and "NOTE: s3/skill/m: its runs and those of base come from 2 versions of evals/" in out, out
    code, out = gate(tmp_path / "regraded", rec("base", 3, 0.5, evals_version="a"), rec("skill", 3, 0.9, evals_version="a", regraded_with="b"))
    assert code == 0 and "come from 2 versions of evals/" in out, out
    for cmd in (["summary"], ["report", "s3"]):  # not only the gate
        assert "come from 2 versions of evals/" in cli(tmp_path, [], *cmd)[1], cmd


def test_the_version_of_the_evals_covers_every_file_that_can_change_a_score(tmp_path, monkeypatch):
    monkeypatch.setattr(harness, "HERE", tmp_path)
    seen = {harness.evals_version()}
    for f in ("graders.py", "hidden/hidden_h1.py", "hard_fixture/base/src/a.py"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
        assert harness.evals_version() not in seen, f
        seen.add(harness.evals_version())
    before = harness.evals_version()
    for f in ("test_x.py", "hard_fixture/.DS_Store", "hidden/__pycache__/a.pyc"):  # these change nothing
        (tmp_path / f).parent.mkdir(exist_ok=True)
        (tmp_path / f).write_text("x")
        assert harness.evals_version() == before, f


def test_a_result_records_the_version_of_the_evals(fake_run):
    [r] = fake_run("s5", "base")
    assert r["evals_version"] == harness.evals_version()


def test_regrade_survives_a_crash_and_keeps_the_old_score(fake_run, tmp_path, monkeypatch, capsys):
    """One bad run used to stop regrade halfway: some results from the new grader, the rest from the old one."""
    fake_run("s5", "base", reps=3)
    monkeypatch.setitem(harness.graders.GRADERS, "s5", lambda repo, report: 1 / 0 if "base-1" in str(repo) else {"recall": 0.7})
    with pytest.raises(SystemExit) as e:
        harness.cmd_regrade(argparse.Namespace(scenario="s5"))
    assert "1 of 3" in str(e.value.code) and "ZeroDivisionError" in capsys.readouterr().err
    got = {r["rep"]: r["metrics"]["recall"] for r in (json.loads(p.read_text()) for p in (tmp_path / "results").glob("*/*/*.json"))}
    assert got == {0: 0.7, 1: 0.0, 2: 0.7}
    assert sum("regraded_with" in json.loads(p.read_text()) for p in (tmp_path / "results").glob("*/*/*.json")) == 2


def test_regrade_wants_a_validated_grader(fake_run, tmp_path, monkeypatch):
    fake_run("s5", "base")
    before = [p.read_text() for p in (tmp_path / "results").glob("*/*/*.json")]
    monkeypatch.setattr(harness, "validate_scenarios", lambda scenarios: False)
    with pytest.raises(SystemExit) as e:
        harness.cmd_regrade(argparse.Namespace(scenario="s5"))
    assert "validation failed" in str(e.value.code)
    assert [p.read_text() for p in (tmp_path / "results").glob("*/*/*.json")] == before


@pytest.mark.parametrize("arms, reps, says", [("base,skil", 1, "no arm skil in s5; it has base, skill"), ("base", 0, "--reps")])
def test_run_refuses_a_typo_before_it_costs_anything(fake_run, arms, reps, says):
    calls = []
    with pytest.raises(SystemExit) as e:
        fake_run("s5", arms, lambda *a: calls.append(a), reps=reps)
    assert says in str(e.value.code) and not calls


def test_an_arm_named_twice_runs_once(fake_run):
    assert len(fake_run("s5", "base,base")) == 1


def test_arms_take_turns(fake_run):
    """With all baseline runs first, a usage limit or a slow hour hits only the skill arm."""
    order = []
    fake_run("s5", None, lambda run_dir, repo, prompt: order.append("skill" if "Skills available" in prompt else "base"), reps=3)
    assert order == ["base", "skill"] * 3


def test_the_agents_path_does_not_name_the_scenario_or_the_arm(fake_run, tmp_path):
    """`pwd` used to print .../uc1/chain-no-review-0/repo: it told the agent which skill had been taken away."""
    seen = []
    [r] = fake_run("uc1", "chain-no-review", lambda run_dir, repo, prompt: seen.extend([run_dir, repo]))
    for p in seen:
        assert "uc1" not in str(p.relative_to(tmp_path)) and "chain" not in str(p.relative_to(tmp_path)), p
    assert r["run_dir"].endswith("/uc1/chain-no-review-0") and (tmp_path / "work" / r["run_dir"] / "repo/src").is_dir()  # for people and `grade`


def test_a_failed_run_can_still_be_found(fake_run, tmp_path):
    def fail(*_):
        raise harness.CodexFailed("no login")

    with pytest.raises(SystemExit):
        fake_run("s5", "base", fail)
    assert len(list((tmp_path / "work").glob("runs/*/s5/base-0/prompt.txt"))) == 1


# ---------------- the codex process ----------------
@pytest.mark.parametrize("end, options, cut", [("sleep 30", ["--timeout", "3"], "timeout"), ("exit 3", [], "exit 3"), ("exit 0", [], None)])
def test_a_run_cut_short_is_marked(tmp_path, end, options, cut):
    """A low score after a timeout is not a miss, and a run without a finished turn did not cost zero tokens."""
    turn = "" if cut == "timeout" else f"echo '{json.dumps(SCORED)}'\n"
    r, [x] = start(tmp_path, f"#!/bin/sh\n{turn}{end}\n", "s5", "base", *options)
    assert x["process"]["cut_short"] == cut and x["process"]["tokens_out"] == (None if cut == "timeout" else 1), r.stderr
    out = cli(tmp_path, [], "report", "s5")[1]
    assert ("1 (1 cut short)" in out) == bool(cut), out


# ---------------- what the event stream says about the process ----------------
def cmd(command, output=""):
    return {"type": "item.completed", "item": {"type": "command_execution", "command": command, "aggregated_output": output}}


def patch(path, status="completed"):
    return {"type": "item.completed", "item": {"type": "file_change", "changes": [{"path": path, "kind": "update"}], "status": status}}


def process(tmp_path, *events):
    (tmp_path / "events.jsonl").write_text("\n".join(e if isinstance(e, str) else json.dumps(e) for e in events))
    return harness.process_metrics(tmp_path / "events.jsonl", 1)


@pytest.mark.parametrize("command, runs", [
    ("pytest -q", 1), ("/bin/zsh -lc 'python -m pytest tests'", 1), ('bash -lc "cd x && ./check"', 1), ("PYTHONPATH=src .venv/bin/python -m pytest", 1),
    ("uv run --with pytest python -m pytest -q", 1), ("uv run pytest", 1), ("cat > tests/t.py <<'E'\nx\nE\npytest -q", 1), ("python3 -m unittest", 1),
    ("timeout 60 pytest -q", 1), ("bash check", 1), ("git status; ./check 2>&1 | tail -3", 1),
    ("cat pytest.ini", 0), ("bash -lc 'rg -n pytest docs AGENTS.md'", 0), ("cat ./check", 0), ("pip install pytest", 0), ("which pytest", 0),
    ("bash -lc 'echo \'\\\'\' x; cat > ci.yml <<\'\"\'\"\'E\'\"\'\"\'\n  pytest\nE'", 0), ("git diff | grep pytest", 0),
    ("pytest --version", 0), ("cat > ci.yml <<'E'\nrun: |\n  pytest -q\nE", 0), ("chmod +x ./check", 0), ("git commit -m 'run pytest'", 0),
])
def test_only_a_test_run_counts_as_one(tmp_path, command, runs):
    assert process(tmp_path, cmd(command))["test_runs"] == runs


@pytest.mark.parametrize("edit, is_source", [
    (patch("/w/repo/src/shop/a.py"), True), (patch("src/shop/a.py"), True), (cmd("sed -i 's/a/b/' src/shop/a.py"), True),
    (cmd("cat > src/shop/a.py <<'E'\nx\nE"), True), (cmd("printf x >> src/shop/a.py"), True), (cmd("cd src/shop && cat > a.py <<'E'\nx\nE"), True),
    (cmd("python3 - <<'E'\nfrom pathlib import Path\np = Path('src/shop/a.py')\np.write_text('x')\nE"), True),
    (cmd("apply_patch <<'E'\n*** Update File: src/shop/a.py\nE"), True), (cmd("bash -lc \"perl -pi -e 's/a/b/' src/shop/a.py\""), True),
    (cmd("sed -i 's/a/b/;s/c/d/' src/shop/a.py"), True), (cmd("cp /tmp/a.py src/shop/"), True), (cmd("cp src/shop/a.py /tmp/"), False),
    (cmd("cd src/shop && cat a.py 2>&1"), False), (cmd("cd src && ls > /tmp/x"), False),
    (patch("/home/me/src/w/repo/tests/test_a.py"), False), (patch("src/shop/a.py", "failed"), False),
    (cmd("cat > tests/test_a.py <<'E'\nx\nE\ngit status", " M src/shop/b.py"), False), (cmd("cat src/shop/a.py 2>/dev/null"), False),
    (cmd("cat > tests/test_a.py <<'E'\nimport sys\nsys.path.insert(0, 'src/')\nE"), False), (cmd("python -c \"print(open('src/shop/a.py').read())\""), False),
])
def test_what_counts_as_a_source_edit(tmp_path, edit, is_source):
    assert process(tmp_path, edit, cmd("pytest -q"))["suite_run_before_src_edit"] == (False if is_source else None)
    assert process(tmp_path, cmd("pytest -q"), edit)["suite_run_before_src_edit"] == (True if is_source else None)


def test_running_the_old_suite_first_is_not_test_first(tmp_path):
    suite, test, source = cmd("pytest -q"), patch("tests/test_a.py"), patch("src/shop/a.py")
    firsts = lambda *e: [process(tmp_path, *e)[k] for k in ("suite_run_before_src_edit", "test_edit_before_src_edit")]
    assert firsts(suite, source, test) == [True, False]
    assert firsts(test, suite, source) == [True, True]
    assert firsts(test, source, suite) == [False, True]
    assert firsts(cmd("cat > tests/test_a.py <<'E'\nx\nE"), source) == [False, True]
    assert firsts(suite, test) == [None, None]  # no source edit, so nothing came before it
    assert "tests_before_src_edit" not in process(tmp_path, suite)  # the name of the pilot's looser reading


def test_a_stray_line_in_the_stream_does_not_lose_the_run(tmp_path):
    assert process(tmp_path, "42", "null", '{"type": "item.completed", "item": null}', cmd("pytest"), SCORED)["test_runs"] == 1


def test_a_long_command_is_read_quickly(tmp_path):
    t0 = time.time()
    process(tmp_path, *(cmd(c) for c in ("uv run " + "--a -b " * 2000 + "x", "sed -i x " * 3000, "cat > a <<'E'\n" + "x 'y z\n" * 20000,
                                         "cd a/src/x\n" + "echo a\n" * 20000, "echo > " + "a" * 50000)))
    assert time.time() - t0 < 20


def test_the_agent_gets_only_the_environment_it_needs(tmp_path, monkeypatch):
    """The agent has network access, so it must not hold the user's tokens. XDG_* would lead from the empty HOME back to the
    user's own config, and EVAL_* gives the eval away."""
    for k in ("GH_TOKEN", "AWS_SECRET_ACCESS_KEY", "SOME_VENDOR_KEY", "XDG_CONFIG_HOME", "EVAL_PY", "PYTHONPATH"):
        monkeypatch.setenv(k, "x" if k != "EVAL_PY" else sys.executable)
    certs = ("SSL_CERT_FILE", "SSL_CERT_DIR", "CURL_CA_BUNDLE", "REQUESTS_CA_BUNDLE", "NODE_EXTRA_CA_CERTS", "GIT_SSL_CAINFO", "CODEX_CA_CERTIFICATE")
    for k in ("LANG", "LC_ALL", "TERM", "https_proxy", "NO_PROXY", *certs):
        monkeypatch.setenv(k, "C" if k in ("LANG", "LC_ALL") else "kept")
    r, [x] = start(tmp_path, f"#!/bin/sh\nenv > \"$TMPDIR/env\"\necho '{json.dumps(SCORED)}'\n", "s5", "base")
    seen = {line.split("=", 1)[0] for line in (tmp_path / "work" / x["run_dir"] / "tmp/env").read_text().splitlines()}
    assert {"PATH", "HOME", "CODEX_HOME", "TMPDIR", "UV_CACHE_DIR", "LANG", "LC_ALL", "TERM", "https_proxy", "NO_PROXY", *certs} <= seen
    assert not [k for k in seen if k not in harness.KEEP_ENV and not k.startswith("LC_")
                and k not in ("HOME", "CODEX_HOME", "TMPDIR", "TMPPREFIX", "UV_CACHE_DIR", "PWD", "OLDPWD", "SHLVL", "_")]


# ---------------- which results are stale ----------------
def test_files_the_system_leaves_behind_do_not_make_a_result_stale(tmp_path):
    (tmp_path / "k/scripts").mkdir(parents=True)
    (tmp_path / "k/SKILL.md").write_text("x")
    before = harness.skill_hash("k", tmp_path)
    (tmp_path / "k/.DS_Store").write_text("junk")
    (tmp_path / "k/scripts/__pycache__").mkdir()
    (tmp_path / "k/scripts/__pycache__/a.pyc").write_text("junk")
    assert harness.skill_hash("k", tmp_path) == before
    (tmp_path / "k/scripts/a.py").write_text("x = 1")
    assert harness.skill_hash("k", tmp_path) != before


def test_the_dashboard_hashes_a_skill_the_same_way(tmp_path):
    sys.path.insert(0, str(Path(harness.__file__).parent.parent / "dashboard"))
    import server
    for d in [*harness.SKILLS.glob("*/SKILL.md")]:
        assert server.skill_hash(d.parent) == harness.skill_hash(d.parent.name), d
    (tmp_path / "k").mkdir()
    (tmp_path / "k/SKILL.md").write_text("x")
    (tmp_path / "k/.DS_Store").write_text("junk")
    assert server.skill_hash(tmp_path / "k") == harness.skill_hash("k", tmp_path)


def test_the_table_counts_scored_runs(tmp_path):
    _, out = gate(tmp_path, rec("base", 5, 0.8), rec("skill", 1, 0.8), rec("skill", 4, None))
    assert "| 5v1 |" in out, out


def test_coverage_notices_a_trigger_case_for_a_skill_that_is_gone(tmp_path):
    """`trig` can only score "not loaded" for a skill that was renamed, and nothing said so."""
    skills = tmp_path / "skills"
    shutil.copytree(harness.SKILLS, skills)
    (skills / "wizard").rename(skills / "wizzard")
    r = subprocess.run([sys.executable, harness.__file__, "coverage"], capture_output=True, text=True, env=dict(os.environ, EVAL_SKILLS=str(skills)))
    assert r.returncode == 1 and "wizard" in r.stderr, r.stdout + r.stderr
    r = subprocess.run([sys.executable, harness.__file__, "coverage"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_the_agent_can_save_a_handoff_where_the_skill_says(tmp_path):
    """`handoff` saves to ~/.agent-handoffs. The sandbox opens a folder only if it is a writable root and exists already."""
    r, [x] = start(tmp_path, f"#!/bin/sh\nprintf '%s\\n' \"$@\" > \"$TMPDIR/args\"\nls -d ~/.agent-handoffs > \"$TMPDIR/there\"\necho '{json.dumps(SCORED)}'\n", "s5", "base")
    run = (tmp_path / "work" / x["run_dir"]).resolve()
    assert (run / "tmp/there").read_text().strip() == f"{run}/home/.agent-handoffs"
    [roots] = [a for a in (run / "tmp/args").read_text().splitlines() if a.startswith("sandbox_workspace_write.writable_roots=")]
    assert f'"{run}/home/.agent-handoffs"' in roots and f'"{run}/home"' not in roots


def alive(pid):
    r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(r) and not r.startswith("Z")


@pytest.mark.parametrize("end, options", [("wait", ["--timeout", "2"]), ("exit 0", [])])
def test_nothing_the_agent_started_outlives_the_run(tmp_path, end, options):
    """A background child used to go on writing into the repo after the run had been graded."""
    r, [x] = start(tmp_path, f"#!/bin/sh\nsleep 60 &\necho $! > \"$TMPDIR/pid\"\necho '{json.dumps(SCORED)}'\n{end}\n", "s5", "base", *options)
    pid = int((tmp_path / "work" / x["run_dir"] / "tmp/pid").read_text())
    time.sleep(0.2)
    left = alive(pid)
    if left:
        os.kill(pid, 9)
    assert not left


def test_a_run_that_starts_after_ctrl_c_ends_at_once(tmp_path, monkeypatch):
    """A worker thread can be between two steps when Ctrl-C comes, and start codex after the others were stopped."""
    stub = tmp_path / "stub"
    stub.write_text("#!/bin/sh\nexec sleep 30\n")
    stub.chmod(0o755)
    (tmp_path / "repo").mkdir()
    monkeypatch.setattr(harness, "CODEX", str(stub))
    monkeypatch.setattr(harness, "INTERRUPTED", threading.Event())
    harness.INTERRUPTED.set()
    t0 = time.time()
    with pytest.raises(harness.CodexFailed):
        harness.execute(tmp_path, tmp_path / "repo", "x", "stub", "none", 20)
    assert time.time() - t0 < 10


@pytest.mark.parametrize("sig, again", [(signal.SIGINT, 0), (signal.SIGTERM, 0), (signal.SIGHUP, 0), (signal.SIGINT, 2)])
def test_ctrl_c_or_a_closed_terminal_stops_codex(tmp_path, sig, again):
    """The agent has a session of its own, so the terminal no longer passes these on to it."""
    code = 'import sys, harness; from pathlib import Path\nharness.validate_scenarios = lambda s: True\nharness.need_executor = lambda m: None\n' \
           'harness.CODEX = sys.argv.pop(1)\nharness.main()'
    stub = tmp_path / "codex"
    # like codex, it cleans up a child in a session of its own when it is interrupted
    stub.write_text(f"""#!{sys.executable}
import os, subprocess
child = subprocess.Popen(["sleep", "60"], start_new_session=True)
for pid in (os.getpid(), child.pid):
    open(f"{tmp_path}/pid.{{pid}}", "w").write(str(pid))
try:
    child.wait()
except KeyboardInterrupt:
    import signal, time
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    child.kill()
    time.sleep({1 if again else 0})
""")
    stub.chmod(0o755)
    p = subprocess.Popen([sys.executable, "-c", code, str(stub), "run", "s5", "--arms", "base", "--reps", "3", "--jobs", "2"], cwd=Path(harness.__file__).parent,
                         env=dict(os.environ, EVAL_WORK=str(tmp_path / "work"), EVAL_RESULTS=str(tmp_path / "results")), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    pids = []
    for _ in range(200):
        pids = [int(f.read_text() or 0) for f in tmp_path.glob("pid.*")]
        if len(pids) == 4 and all(pids):
            break
        time.sleep(0.1)
    p.send_signal(sig)
    for _ in range(again):  # an impatient user: it used to end the clean-up, and codex ran on
        time.sleep(0.5)
        p.send_signal(sig)
    try:
        assert p.wait(15) != 0
    finally:
        left = [q for q in pids if alive(q)]
        for q in left:
            os.kill(q, 9)
        p.kill()
    assert len(pids) == 4 and not left and len(list(tmp_path.glob("pid.*"))) == 4 and not (tmp_path / "results").exists()


@pytest.mark.parametrize("scenario", ["s1", "f1", "orch", "h1"])
def test_the_lock_file_of_uv_run_is_not_an_edit(tmp_path, scenario):
    """An agent that runs its tests with `uv run` leaves uv.lock behind. That counted as a file outside its ticket."""
    import graders
    repo = tmp_path / "repo"
    harness.build_repo(repo, scenario, next(iter(harness.S.SCENARIOS[scenario]["arms"])))
    before = graders.changed_files(repo), graders.git(repo, "status", "--porcelain")
    (repo / "uv.lock").write_text("version = 1\n")
    assert (graders.changed_files(repo), graders.git(repo, "status", "--porcelain")) == before
    (repo / "stray.toml").write_text("")
    assert "stray.toml" in graders.changed_files(repo)


def test_a_cut_off_character_does_not_lose_the_run(tmp_path):
    """Codex was killed in the middle of writing an "é"."""
    events = tmp_path / "events.jsonl"
    events.write_bytes(b'{"type": "turn.completed", "usage": {"input_tokens": 5, "output_tokens": 7}}\n{"type": "item.completed", "text": "caf\xc3')
    assert harness.process_metrics(events, 1)["tokens_out"] == 7
