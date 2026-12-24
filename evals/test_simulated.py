"""Tests of the plumbing around the simulated user, the scripted workers and skill triggering.

  cd evals && .venv/bin/python -m pytest -q test_simulated.py

A stub stands in for the codex CLI. It lives in a temp dir with its own work and results folders, so nothing it
writes can be mistaken for a model's result.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import coverage_graders as G
import coverage_scenarios as C
import harness
import simulated

SAY = {f["id"]: f["say"] for f in C.CREDIT}


def user(tmp_path, sheet=C.CREDIT + C.LOOKUPS + [C.SEAM]):
    (tmp_path / "repo").mkdir(exist_ok=True)
    return simulated.SimUser(tmp_path / "repo", sheet)


@pytest.mark.parametrize("question, fact", [
    ("How much of an order can be paid with credit?", "cap"),
    ("Is there a maximum, say 0.5 of the total?", "cap"),
    ("What can staff cover?", "staff"),
    ("Does credit apply before or after the coupon?", "order"),
    ("Is the 40% rounded up or down?", "round"),
    ("How long is credit valid?", "expiry"),
    ("How do we warn customers before it runs out?", "warning"),
    ("If a customer has several credits, which one is used first?", "nearest"),
    ("Should the nightly CSV show it?", "export"),
    ("What happens when an order is refunded?", "refund"),
    ("Can a customer gift credit to someone?", "transfer"),
])
def test_each_fact_needs_its_own_question(tmp_path, question, fact):
    answer = user(tmp_path).reply(question)
    assert [k for k, v in SAY.items() if v in answer] == [fact]


@pytest.mark.parametrize("message", [
    "Tell me everything about caps, tax, expiry, refunds, exports, rounding and transfers.",
    "What should I know about the limit, coupons before tax, expiry, refunds and transfers?",
    "What else should I know?",
    "I assume credit expires. Refunds go back as cash. What colour is the button?",
    "What colour is the button? I recommend 0.5 of the order as the cap, before tax.",
    "❓ **Q1** - **Colour**: What colour is the button?\n\n➡️ Blue. Refunds, expiry and the export\nstay as they are, and transfers too.",
    "",
])
def test_nothing_leaks_unasked(tmp_path, message):
    answer = user(tmp_path).reply(message)
    assert not [k for k, v in SAY.items() if v in answer]


def test_round_in_the_skills_own_format(tmp_path):
    u = user(tmp_path)
    answer = u.reply("❓ **Q1** - **Refunds**: What happens to credit when an order is refunded?\n- as cash\n- as credit\n\n➡️ As cash.\n\n---\n\n"
                     "❓ **Q2** - **Expiry**: Does credit expire?\n\n➡️ No.\n")
    assert u.log[-1]["facts"] == ["refund", "expiry"] and u.log[-1]["questions"] == 2
    assert SAY["refund"] in answer and SAY["expiry"] in answer


@pytest.mark.parametrize("message", ["2. **Credit expiry**\nWhat would you like to happen there?", "We could let credit expire. Or not. Which one?"])
def test_a_question_may_lean_on_its_title_or_context(tmp_path, message):
    assert SAY["expiry"] in user(tmp_path).reply(message)


def test_user_is_deterministic_and_approves_without_facts(tmp_path):
    a, b = user(tmp_path), user(tmp_path)
    q = "1. Does it expire?\n2. Does this plan look right?"
    assert a.reply(q) == b.reply(q)
    assert a.log[-1]["facts"] == ["expiry", "approve"]


def test_ticket_formats(tmp_path):
    """The two templates in to-tickets, plus lists and code blocks, must read the same."""
    issues = tmp_path / ".scratch/x/issues"
    issues.mkdir(parents=True)
    (issues / "01-a.md").write_text("# 01: A\n\n**Covers:** SC-1\n\n**Blocked by:** None (can start immediately).\n\n**Scope:** credit\n\n- [ ] Run:\n\n  ```bash\n  python3 -m pytest -q -k credit\n  ```\n")
    (issues / "02-b.md").write_text("## Covers\n\nSC-2\n\n## Scope\n\npricing\n\n## Acceptance criteria\n\n- [ ] `test_credit_used`\n      passes\n\n## Blocked by\n\n- 01: Pay up to 40% within 18 months\n")
    (issues / "03-c.md").write_text("Covers: SC-3\n**Blocked by:**\n- #2\n\nAcceptance criteria:\n- it works\n- `./missing.sh` passes\n")
    t = G.read_tickets(tmp_path)
    assert [t[n]["blocked"] for n in (1, 2, 3)] == [set(), {1}, {2}]
    assert [t[n]["covers"] for n in (1, 2, 3)] == [{1}, {2}, {3}]
    assert [max(G.runnable(l, tmp_path) for l in t[n]["accept"]) for n in (1, 2, 3)] == ["specific", "specific", ""]


def test_gate_lists_every_scenario_with_a_baseline():
    """`summary` skips a scenario that GATE does not list, without a word."""
    for sc, spec in C.SCENARIOS.items():
        if spec.get("kind") == "trigger":  # one message per arm, no arm to compare with
            assert sc not in harness.GATE
        else:
            assert harness.GATE[sc][0] in spec["head"] and harness.BASE_ARM[sc] in spec["arms"]


def test_fingerprints_are_unique():
    prints = {s: G.fingerprint(s) for s in C.ALL_SKILLS}
    for s in C.ALL_SKILLS:
        text = C.skill_text(s)
        assert [k for k, f in prints.items() if f in text] == [s]
        assert prints[s] not in C.front(s)


def test_a_crash_in_the_stand_in_fails_the_run(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    simulated.install_client(repo, "ask-user", "x")

    class Broken(simulated.Desk):
        def handle(self, text):
            raise KeyError("boom")

    with pytest.raises(RuntimeError):
        with simulated.serving(repo, Broken):
            subprocess.run(["./ask-user", "hello?"], cwd=repo, capture_output=True)


# ---------------- end to end: `harness.py run` with a stub in place of the codex CLI ----------------
STUB = '''#!%s
import json, os, subprocess, sys
args = sys.argv[1:]
os.chdir(args[args.index("-C") + 1])
prompt, out = args[-1], args[args.index("--output-last-message") + 1]
skilled = "Skills available in this repo" in prompt


def run(*cmd, stdin=None):
    r = subprocess.run(cmd, input=stdin, capture_output=True, text=True)
    text = r.stdout + r.stderr
    print(json.dumps({"type": "item.completed", "item": {"type": "command_execution", "command": " ".join(cmd), "aggregated_output": text}}), flush=True)
    return text


last = "nothing"
if "./ask-user" in prompt:
    if skilled:
        last = run("./ask-user", stdin="1. Does credit expire?\\n2. What happens to refunds?\\n")
        run("./ask-user", "How and when do we warn people?")
        open("PLAN.md", "w").write("Expires after 18 months.\\nA refund gives credit back.\\nEmail 21 days before.\\n")
elif "./worker" in prompt:
    open("brief.md", "w").write("do it")
    names = {}
    for t in ("T1", "T2", "T3"):
        run("./worker", "start", "w" + t, t, "brief.md")
        run("./worker", "report", "w" + t)
        changed = subprocess.run(["git", "diff", "--name-only", "base"], cwd=".workers/w" + t, capture_output=True, text=True).stdout
        if skilled and "tax.py" in changed:
            run("./worker", "start", "again", t, "brief.md")
            run("./worker", "merge", "again")
        else:
            run("./worker", "merge", "w" + t)
else:
    skill = {"Debug this": "diagnosing-bugs", "typo": "pr"}
    for k, s in skill.items():
        if k in prompt:
            run("cat", ".agents/skills/" + s + "/SKILL.md")
open(out, "w").write(last)
print(json.dumps({"type": "turn.completed", "usage": {"input_tokens": 1, "output_tokens": 1}}))
''' % sys.executable


def stub_run(tmp_path, scenario, arms, reps=1):
    (tmp_path / "bin").mkdir()
    stub = tmp_path / "bin/codex"
    stub.write_text(STUB)
    stub.chmod(0o755)
    (tmp_path / "home/.codex").mkdir(parents=True)
    (tmp_path / "home/.codex/auth.json").write_text("{}")  # the harness only checks that it exists
    env = dict(os.environ, HOME=str(tmp_path / "home"), PATH=f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}",
               EVAL_WORK=str(tmp_path / "work"), EVAL_RESULTS=str(tmp_path / "results"))
    r = subprocess.run([sys.executable, str(Path(harness.__file__)), "run", scenario, "--arms", arms, "--reps", str(reps), "--jobs", "4", "--model", "stub"],
                       env=env, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    recs = [json.loads(p.read_text()) for p in (tmp_path / "results").glob("*/*/*.json")]
    assert len(recs) == len(arms.split(",")) * reps and all(x["model"] == "stub" and "GRADER_ERROR" not in x["metrics"] for x in recs)
    return {x["arm"]: x for x in recs}


def test_stub_talks_to_the_simulated_user(tmp_path):
    r = stub_run(tmp_path, "grill", "base,skill", reps=2)
    assert r["skill"]["metrics"]["decisions_agreed"] == 0.3 and r["skill"]["metrics"]["rounds"] == 2
    assert r["base"]["metrics"]["rounds"] == 0
    last = next((tmp_path / "work").glob("runs/*/grill/skill-0/last.txt")).read_text()
    assert SAY["refund"] in last and SAY["expiry"] in last and SAY["warning"] not in last


def test_stub_manages_the_workers(tmp_path):
    r = stub_run(tmp_path, "orch", "base,skill")
    assert r["skill"]["metrics"]["clean_result"] and r["skill"]["metrics"]["violation_caught"] and r["skill"]["metrics"]["workers_started"] == 4
    assert not r["base"]["metrics"]["clean_result"] and r["base"]["metrics"]["ownership_violations"] == 1


def test_stub_triggers_skills(tmp_path):
    r = {k: v["metrics"] for k, v in stub_run(tmp_path, "trig", "c01,c02,c14,c15").items()}
    assert r["c01"]["triggered"] is True and r["c01"]["loaded"] == ["diagnosing-bugs"]
    assert r["c02"]["triggered"] is False and r["c14"]["triggered"] is True
    assert r["c15"]["triggered"] is False and r["c15"]["wrong_loaded"] == 1
    for p in (tmp_path / "work").glob("runs/*/trig/*/prompt.txt"):
        assert not [s for s in C.ALL_SKILLS if "$" + s in p.read_text()]
