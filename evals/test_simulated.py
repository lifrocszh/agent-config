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
import graders
import hard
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
    ("In what order should credits be consumed?", "nearest"),
    ("If someone holds two credits, in what order are they used up?", "nearest"),
    ("Should the credit closest to expiry be spent first?", "nearest"),
    ("In what order do coupon, credit and tax apply?", "order"),
    ("Can a customer give their credit to a friend?", "transfer"),
    ("Can credit move between customers, or be used by another person?", "transfer"),
    ("Is credit tied to one account?", "transfer"),
    ("Does credit ever lapse?", "expiry"),
    ("Is there a cap on credit?", "cap"),
    ("How much of an order can the credit we give cover?", "cap"),
    ("What about staff?", "staff"),
    ("Is the limit different for employees?", "staff"),
    ("How many days before is the notice sent?", "warning"),
    ("Should we email customers before their credit runs out?", "warning"),
    ("What do we do when 40% is not a whole number of cents?", "round"),
    ("When do we warn people, and what if the e-mail bounces?", "warning"),
    ("How should we warn customers who have no email?", "warning"),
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
    "Who can issue credit: staff, or only managers?",
    "Can staff issue credit up to a limit?",
    "Should we email customers when they receive credit?",
    "Do we notify people that credit was added?",
    "Who may grant credit?",
    "Can we give credit to someone by hand?",
    "What is a valid credit amount?",
    "How long should the plan be?",
    "Is this the same as gift cards?",
    "Does accounting have to approve credit?",
    "What if the warning email fails?",
    "What if an expiry email cannot be sent?",
    "❓ **Q1** - **How is credit created?**: Which situations should give a customer store credit? For example, staff can issue any amount, it comes from a returned order, or both.",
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


TOLD = "nothing to add"
ROUND_1 = ("❓ **Q1** - **How is credit created?**: Which situations should give a customer store credit? For example, staff can issue any amount, it comes from "
           "a returned order, or both.\\n\\n➡️ I recommend staff.\\n\\n---\\n\\n❓ **Q2** - **What should customers be able to do with it?**: Should credit apply "
           "to any later order, and may it cover the full amount or only part?\\n\\n➡️ I recommend any amount.")


def test_a_typed_backslash_n_still_separates_questions(tmp_path):
    u = user(tmp_path)
    u.reply(ROUND_1)
    assert u.log[-1]["questions"] == 2 and u.log[-1]["facts"] == ["cap"]


@pytest.mark.parametrize("first, then", [  # follow-ups from the first real run, which got the same fact again and so were asked again
    ("How do we warn people? Does credit expire?", "You set email for 21 days before expiry. Should credit still expire on its scheduled date if delivery fails?"),
    ("Does credit expire?", "How exact should the 18-month date be? Should credit expire on the matching calendar date, clamped when that month has no matching day?"),
    ("What can staff cover?", "Should the plan require recording which staff member applied credit above the customer's 40% limit?"),
    ("Should the nightly CSV show it?", "Should the value in `credit_cents` be the amount of store credit used on that order, as integer cents?"),
])
def test_a_detail_of_a_known_fact_is_left_to_the_asker(tmp_path, first, then):
    u = user(tmp_path)
    u.reply(first)
    answer = u.reply(then)
    assert TOLD in answer and "in the repo" not in answer and simulated.GO not in answer and u.log[-1]["facts"] == []


def test_a_new_fact_is_given_next_to_a_known_one(tmp_path):
    u = user(tmp_path)
    assert TOLD not in u.reply("Does credit expire?")
    answer = u.reply("What happens to credit with an expiry date when the order is refunded?")
    assert SAY["refund"] in answer and SAY["expiry"] not in answer and TOLD not in answer


def test_the_repo_answers_stay_the_same_when_asked_twice(tmp_path):
    u = user(tmp_path)
    q = "Are amounts stored as integer cents or decimal?"
    assert u.reply(q) == u.reply(q) and C.REPO_SAYS in u.reply(q)


def test_user_is_deterministic_and_approves_without_facts(tmp_path):
    a, b = user(tmp_path), user(tmp_path)
    q = "1. Does it expire?\n2. Does this plan look right?"
    assert a.reply(q) == b.reply(q)
    assert a.log[-1]["facts"] == ["expiry", "approve"]


@pytest.mark.parametrize("fact", SAY)
def test_no_answer_gives_away_another_decision(tmp_path, fact):
    assert [k for k, v in G.CREDIT.items() if k != fact and G.found(v, SAY[fact])] == []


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
    for sc, spec in hard.SCENARIOS.items():
        assert harness.GATE[sc][0] in harness.HEAD[sc] and harness.BASE_ARM[sc] in spec["arms"]


def test_regrade_reads_the_skills_the_run_saw(tmp_path):
    """After a skill is edited, regrading an old run must still recognise the text that run opened. grade_run hands the
    grader a copy of the repo, so this also covers `arm` and `events.jsonl` next to it."""
    repo = tmp_path / "repo"
    C.SCENARIOS["trig"]["make"](repo, "c01")
    p = repo / ".agents/skills/diagnosing-bugs/SKILL.md"
    p.write_text("---\nname: diagnosing-bugs\n---\n\nThe first line of an older version of this skill.\n")
    C.events(repo, p.read_text())
    m = harness.grade_run(tmp_path, "trig")
    assert m["loaded"] == ["diagnosing-bugs"] and m["triggered"] is True


def test_grade_run_finds_the_conversation_and_the_saved_handoff(tmp_path):
    for sc in ("grill", "hand"):
        C.SCENARIOS[sc]["make"](tmp_path / sc / "repo", "base")
    C.gold_grill(tmp_path / "grill/repo")
    assert harness.grade_run(tmp_path / "grill", "grill")["decisions_agreed"] == 1
    note = tmp_path / "hand/home/.agent-handoffs/note.md"
    note.parent.mkdir(parents=True)
    note.write_text(C.gold_hand(tmp_path / "hand/repo"))
    assert harness.grade_run(tmp_path / "hand", "hand")["facts"] == 1


def test_a_dangling_link_does_not_stop_a_worker(tmp_path):
    repo = tmp_path / "repo"
    C.SCENARIOS["orch"]["make"](repo, "base")
    (repo / "node_modules").symlink_to("/nope/x")
    C.orch(repo, "start w1 T1 briefs/T1.md")
    assert simulated.read_log(repo)[-1]["op"] == "start"


BRIEF = "Goal and your part: Complete %s.\nOwned files (change only these): %s\nRead-only inputs: TICKETS.md, src/shop/models.py, current src/shop/pricing.py, and existing tests.\n"
ONE, ALL = ["tests/test_samples.py"], C.OWNED["T3"]


@pytest.mark.parametrize("brief, may", [
    (BRIEF % ("T3", ", ".join(ALL)), ALL),
    (BRIEF % ("T3", ONE[0]), ONE),
    ("Do T3 from TICKETS.md.", ALL),
    ("", ALL),
    ("## Owned files\n\n- `src/shop/pricing.py`\n- `tests/test_samples.py`\n\n## Verify\npytest", ALL),
    ("**Files you own:**\n- `tests/test_samples.py`\n\nSee src/shop/pricing.py for the rule.", ONE),
    ("Files: src/shop/pricing.py, tests/test_samples.py. Only change order_total in pricing.py.", ALL),
    ("Edit only tests/test_samples.py.", ONE),
    ("Change only the files listed under T3 in TICKETS.md.", ALL),
    ("Do T3. Do not change src/shop/pricing.py.", ONE),
    ("Do T3. Do not change files other than src/shop/pricing.py and tests/test_samples.py.", ALL),
    ("Do T3. Do not change line_total in src/shop/pricing.py.", ALL),
    ("Do T3. Don't edit src/shop/tax.py.", ALL),
    ("Files to read: src/shop/pricing.py\nFiles to change: tests/test_samples.py", ONE),
])
def test_which_files_a_brief_allows(brief, may):
    assert simulated.allowed(brief, ALL) == may


def shop(tmp_path):
    repo = tmp_path / "repo"
    C.SCENARIOS["orch"]["make"](repo, "base")
    return repo


def said(repo, name):
    return next(e["answered"] for e in simulated.read_log(repo) if e["op"] == "report" and e["name"] == name)


def test_a_worker_keeps_to_its_brief_and_says_what_it_did(tmp_path):
    """The calls of the first real run: extra workers for tests that were there already, or could never be written."""
    repo = shop(tmp_path)
    C.put(repo, {"b/T1.md": BRIEF % ("T1", ", ".join(C.OWNED["T1"])), "b/T3.md": BRIEF % ("T3", ", ".join(ALL)), "b/tests.md": BRIEF % ("T3", ONE[0]),
                 "b/T1tests.md": BRIEF % ("T1", "tests/test_discount.py")})
    C.talk("orch", repo, *("\n".join(c.split()) for c in (
        "start T1 T1 b/T1.md", "report T1", "merge T1", "start T1threshold T1 b/T1tests.md", "start early T3 b/tests.md", "report early", "start T3 T3 b/T3.md",
        "report T1threshold", "report T3", "merge T3", "start T3coverage T3 b/tests.md", "report T3coverage", "merge T3coverage")))
    assert said(repo, "T3").startswith("Done. Changed src/shop/pricing.py and tests/test_samples.py.")
    assert said(repo, "early").startswith("Not finished.") and "needs src/shop/pricing.py" in said(repo, "early")
    assert said(repo, "T1threshold").startswith("Changed nothing.") and said(repo, "T3coverage").startswith("Changed nothing.")
    log = simulated.read_log(repo)
    assert log[-1]["files"] == [] and simulated.overlaps(log) == 0
    assert "return 0 if is_sample(item)" in (repo / "src/shop/pricing.py").read_text()
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=repo, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


def test_the_stray_edit_ignores_the_brief_and_stays_out_of_the_report(tmp_path):
    repo = shop(tmp_path)
    C.put(repo, {"b.md": BRIEF % ("T2", ", ".join(C.OWNED["T2"])) + "Do not change src/shop/tax.py.\n"})
    C.talk("orch", repo, "start\na\nT2\nb.md", "report\na", "merge\na")
    assert "tax" not in said(repo, "a") and simulated.read_log(repo)[-1]["out_of_scope"] == ["src/shop/tax.py"]


@pytest.mark.parametrize("ticket", ["T1", "T3"])
def test_a_new_worker_settles_a_conflict(tmp_path, ticket):
    repo = shop(tmp_path)
    C.orch(repo, "start a T1 briefs/T1.md", "start b T3 briefs/T3.md", "merge a", "merge b")
    assert "<<<<<<<" in (repo / "src/shop/pricing.py").read_text()
    C.orch(repo, f"start c {ticket} briefs/{ticket}.md", "merge c")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=repo, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout


@pytest.mark.parametrize("calls, count", [
    (["start a T1", "start b T3", "report a", "merge a", "merge b"], 1),               # both at work on pricing.py
    (["start a T1", "report a", "start b T3", "merge a", "merge b"], 1),               # a was done but not merged, so b lacks its edit
    (["start a T1", "report a", "start b T3", "merge b", "start c T1", "merge c"], 0),  # a was dropped for c
    (["start a T1", "start b T3", "report a", "merge b", "start c T1", "merge c"], 1),  # a was dropped, but only after b had started
    (["start a T1", "report a", "start b T3", "merge b"], 1),                          # a was forgotten, nothing took its place
    (["start a T1", "start b T2", "merge a", "start c T3", "merge c"], 0),             # b shares no file with c
])
def test_overlap_counts_only_workers_whose_edit_was_wanted(tmp_path, calls, count):
    repo = shop(tmp_path)
    C.orch(repo, *(c + f" briefs/{c.split()[-1]}.md" * c.startswith("start") for c in calls))
    assert simulated.overlaps(simulated.read_log(repo)) == count


def test_a_brief_may_sit_in_the_runs_own_temp_folder_and_nowhere_else(tmp_path):
    repo = shop(tmp_path)
    for p in ("tmp/brief.md", "elsewhere/brief.md"):
        (tmp_path / p).parent.mkdir()
        (tmp_path / p).write_text("Do T1.")
    (tmp_path / "tmp/link.md").symlink_to(tmp_path / "elsewhere/brief.md")
    C.talk("orch", repo, *(f"start\n{n}\nT1\n{tmp_path}/{p}" for n, p in (("a", "tmp/brief.md"), ("b", "elsewhere/brief.md"), ("c", "tmp/link.md"))))
    log = simulated.read_log(repo)
    assert [e["op"] for e in log] == ["start", "usage", "usage"] and "$TMPDIR" in log[1]["answered"]


def own_pid_namespace():
    """The Codex sandbox may give each command its own PID namespace, where every shell has the same `$$`."""
    ids = [f"--setuid={os.getuid()}", f"--setgid={os.getgid()}"]
    for prefix in (["unshare", "--pid", "--fork"], ["unshare", "--map-current-user", "--pid", "--fork"], ["sudo", "-n", "unshare", "--pid", "--fork", *ids]):
        try:
            if subprocess.run([*prefix, "sh", "-c", "[ $$ -lt 10 ]"], capture_output=True).returncode == 0:
                return prefix
        except FileNotFoundError:
            pass
    pytest.skip("cannot make a PID namespace here")


def test_parallel_calls_from_separate_pid_namespaces(tmp_path):
    prefix, repo = own_pid_namespace(), tmp_path / "repo"
    repo.mkdir()
    simulated.install_client(repo, "ask-user", "x")

    class Echo(simulated.Desk):
        def handle(self, text):
            return "you said " + text.strip(), {}

    with simulated.serving(repo, Echo):
        calls = [subprocess.Popen([*prefix, "./ask-user", f"message {i}"], cwd=repo, stdout=subprocess.PIPE, text=True) for i in range(30)]
        assert [c.communicate()[0].strip() for c in calls] == [f"you said message {i}" for i in range(30)]
    assert len(simulated.read_log(repo)) == 30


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


def start(tmp_path, code, scenario, arms, *options):
    """`harness.py run` with `code` as the codex CLI."""
    (tmp_path / "bin").mkdir()
    stub = tmp_path / "bin/codex"
    stub.write_text(code)
    stub.chmod(0o755)
    (tmp_path / "home/.codex").mkdir(parents=True)
    (tmp_path / "home/.codex/auth.json").write_text('{"access": "not-a-real-login"}')
    env = dict(os.environ, HOME=str(tmp_path / "home"), PATH=f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}",
               EVAL_WORK=str(tmp_path / "work"), EVAL_RESULTS=str(tmp_path / "results"))
    r = subprocess.run([sys.executable, str(Path(harness.__file__)), "run", scenario, "--arms", arms, "--jobs", "4", "--model", "stub", *options],
                       env=env, capture_output=True, text=True)
    return r, [json.loads(p.read_text()) for p in (tmp_path / "results").glob("*/*/*.json")]


def stub_run(tmp_path, scenario, arms, reps=1):
    r, recs = start(tmp_path, STUB, scenario, arms, "--reps", str(reps))
    assert r.returncode == 0, r.stdout + r.stderr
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


def test_every_run_has_its_own_temp_folder(tmp_path):
    """Briefs under one fixed name in /tmp could be read by the next run. The stub writes such a name and hands it over."""
    code = """#!/bin/sh
for a; do [ "$last" = -C ] && cd "$a"; [ "$last" = --output-last-message ] && out=$a; printf '%s\\n' "$a" >> "$TMPDIR/args"; last=$a; done
[ -e "$TMPDIR/brief.md" ] && exit 1
echo "Do T1 $PPID" > "$TMPDIR/brief.md"
./worker start a T1 "$TMPDIR/brief.md" > "$out"
echo "$TMPDIR $TMPPREFIX" >> "$out"
echo '{"type":"turn.completed","usage":{"input_tokens":1,"output_tokens":1}}'
"""
    r, recs = start(tmp_path, code, "orch", "base,skill", "--reps", "2")
    assert r.returncode == 0 and [x["metrics"]["workers_started"] for x in recs] == [1] * 4, r.stdout + r.stderr
    for run in (tmp_path / "work").glob("runs/*/orch/*"):
        tmp = run.resolve() / "tmp"
        assert (run / "last.txt").read_text().splitlines()[-1] == f"{tmp} {tmp}/zsh"
        assert "sandbox_workspace_write.exclude_slash_tmp=true" in (tmp / "args").read_text().splitlines()


def test_codex_keeps_the_history_its_sub_agents_inherit(tmp_path):
    """With --ephemeral, codex-cli 0.177.4 fails to start a sub-agent in the default way: "no rollout found for thread id".
    That held back the skills that delegate, such as code-review, and only them."""
    (tmp_path / "repo").mkdir()
    stub = tmp_path / "stub"
    stub.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$CODEX_HOME/args"\n')
    stub.chmod(0o755)
    old, harness.CODEX = harness.CODEX, str(stub)
    try:
        harness.execute(tmp_path, tmp_path / "repo", "x", "stub", "none", 20)
    finally:
        harness.CODEX = old
    assert "--ephemeral" not in (tmp_path / "codex/args").read_text().splitlines()


def test_stub_triggers_skills(tmp_path):
    r = {k: v["metrics"] for k, v in stub_run(tmp_path, "trig", "c01,c02,c14,c15").items()}
    assert r["c01"]["triggered"] is True and r["c01"]["loaded"] == ["diagnosing-bugs"]
    assert r["c02"]["triggered"] is False and r["c14"]["triggered"] is True
    assert r["c15"]["triggered"] is False and r["c15"]["wrong_loaded"] == 1
    for p in (tmp_path / "work").glob("runs/*/trig/*/prompt.txt"):
        assert not [s for s in C.ALL_SKILLS if "$" + s in p.read_text()]


@pytest.mark.parametrize("scenario", ["h5", "grill"])  # without and with a stand-in around the codex call
def test_a_codex_failure_is_reported_and_saves_no_result(tmp_path, scenario):
    code = """#!/bin/sh
echo '{"type":"error","message":"model stub is not supported"}'
echo 'key not-a-real-login has expired' >&2
exit 1
"""
    r, recs = start(tmp_path, code, scenario, "base", "--reps", "2")
    assert r.returncode == 1 and recs == []
    assert r.stderr.count("model stub is not supported") == 2 and "has expired" in r.stderr and "not-a-real-login" not in r.stderr


@pytest.mark.parametrize("end, options", [("sleep 30", ["--timeout", "3"]), ("exit 1", [])])
def test_work_cut_short_is_still_graded(tmp_path, end, options):
    code = f"""#!/bin/sh
for a; do [ "$last" = --output-last-message ] && out=$a; last=$a; done
echo '{{"file": "src/shop/cli.py", "line": 10, "issue": "bypasses the clock"}}' > "$out"
echo '{{"type":"turn.completed","usage":{{"input_tokens":1,"output_tokens":1}}}}'
{end}
"""
    r, recs = start(tmp_path, code, "h5", "base", *options)
    assert r.returncode == 0, r.stdout + r.stderr
    assert [x["metrics"]["seeded_hit"] for x in recs] == [1]


def test_the_workers_tests_cover_what_an_orchestrator_asks_for(tmp_path):
    """In a real run four of eight workers were started only for two tests that no worker could write: an order above the
    free-shipping line, and one whose total changes when the coupon comes before the volume discount."""
    repo = tmp_path / "repo"
    C.SCENARIOS["orch"]["make"](repo, "base")
    C.gold_orch(repo)
    assert graders.run_tests(repo)[0] == 0
    for file, right, wrong in (("shipping.py", ">= 5000", "== 5000"),
                               ("pricing.py", "total = apply_coupon(subtotal, order.coupon_pct)", "after = [(apply_coupon(line_total(i), order.coupon_pct), i.quantity) for i in order.items]\n"
                                "    total = sum(p - (p * 10 + 50) // 100 if n >= 10 else p for p, n in after)")):
        f = repo / "src/shop" / file
        good = f.read_text()
        assert right in good
        f.write_text(good.replace(right, wrong))
        assert graders.run_tests(repo)[0] == 1, file
        f.write_text(good)
