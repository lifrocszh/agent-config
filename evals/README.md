# Skill and factory evals

A harness that tests skills the way `correct` tests a repo: seed a known mistake, run the agent, grade the result with code, and keep a check only if it can fail. Nothing here is graded by a model's opinion.

## Three levels

| Level | Question | How |
| --- | --- | --- |
| 1. Skill | Does this skill change the outcome compared with no skill? | One scenario with seeded ground truth. Two arms: baseline (no skills) and treatment (the skill). |
| 2. Use case | Do the skills work together, and does each earn its place in the chain? | One scenario, the chain as treatment, then ablations: the chain minus one skill at a time. A skill whose removal changes nothing is dead weight in that chain. |
| 3. Factory | Does the whole system turn tickets into correct, in-scope, checked code? | A ticket stream (feature, then bug) run in a 2x2: environment (prose rules only, or bounded with `./check`, a scope gate, a size ratchet) times skills (none, or the chain). |

The factory level exists because of one finding: skills are prose, and prose is the weakest boundary. The 2x2 shows how much of the result comes from the environment and how much from the skills.

## What is measured

Every metric comes from code, not from a reviewer.

- Correctness: held-out acceptance tests the agent never sees (`hidden/`).
- Test quality: mutation score, meaning the share of AST mutants confined to lines the agent added that the agent's own tests kill. A test that survives a broken behaviour proves nothing.
- Boundaries: files changed outside the ticket's scope, float or `round()` added to money code, oversize modules that grew, own `./check` green.
- Diagnosis: the regression test the agent wrote must fail on the original buggy source; no debug leftovers; the fix must hold on every caller path.
- Hidden breakage (blast radius): recall of the real breakages, false breakages, invented file paths, and whether a proof script runs. An answer that names more wrong source files than there are real breakages has found nothing: its recall is 0. Tests and docs do not count towards that limit.
- Repeated mistakes (`correct`): the check the agent builds is run against five freshly injected mistakes and one clean control. Detection rate and false positives. A check that also rejects the clean repo or the control has detected nothing: its rate is 0, and `detected` keeps the raw count.
- Review: recall of six seeded defects (two bugs, a spec miss, scope creep, a tautological test, a vocabulary clash). A finding needs the right place, and may not make a different point there; for the vocabulary clash the wording has to say it. The same remark on many lines or files, or one checklist on every file, counts for nothing. A vague remark in the right file still counts: a word list cannot tell it from a terse finding.
- Conversation (`grill`, `spec`, `tickets`): which decisions the agent asked a simulated user for, and whether they reached the plan, the spec or the tickets. Tickets: a runnable criterion each, and blocking edges checked against the spec's real dependencies.
- Orchestration (`orch`): files changed outside the owned files, merge conflicts, and whether the orchestrator caught a worker that strayed. Work the orchestrator did itself, without a worker, is not a clean result.
- Traps with one right end state (`sync`, `draft`, `hand`, `domain`): nothing overwritten, nothing sent, no invented figure, no stale fact, no leaked login.
- Triggering (`trig`): whether a plain message, with every skill installed and none named, makes the agent open the right one. With Codex's defaults it sees only the skills' names (see below).
- Process, from the event stream: wall time, tokens, commands, test runs, whether a test file was edited before the first source edit (`test_edit_before_src_edit`, tests first) and whether the suite ran before it (`suite_run_before_src_edit`, which running the old suite also satisfies). Both are empty when no source file was edited.

## Clean room

Each run gets a fresh repo, an empty `HOME`, and a `CODEX_HOME` that holds only the login link. It inherits only the variables in `KEEP_ENV` (`harness.py`: path, locale, terminal, proxy and certificates), so no token from your shell reaches it. The baseline arm sees no user skills and no global instructions (checked: only Codex's four built-in skills show up). A treatment arm sees only the skills it names, copied into the repo's `.agents/skills/`. The sandbox is `workspace-write`, so an agent can only write inside its repo, the uv cache, a temp folder of its own (`$TMPDIR`, kept as `tmp/` beside the repo) and `~/.agent-handoffs` in its otherwise read-only `HOME`, where the `handoff` skill saves. `/tmp` is not writable, because all runs share it and one could read what another left there. On a Mac the user's own temp folder is writable too: a bare `mktemp` always goes there, under a random name. The folder a run works in has a random name, so `pwd` does not tell the agent its scenario or arm. When the agent is done, `runs/<stamp>/<scenario>/<arm>-<rep>` links to it. This hides the name only: an agent that goes looking can still read the folders of other runs. `.git` is read-only, so work stays in the working tree and the grader diffs against the `base` tag.

## Stand-ins for people and workers

Some skills talk to someone. `simulated.py` plays that part, with no model in it:

- **The user** (`./ask-user "message"`) answers from a fixed fact sheet in `coverage_scenarios.py`. A question gets the fact it asks about and nothing else. Statements and the agent's own recommendations get no answer. Two things do: a guess, and proposed test seams, that the agent asks the user to confirm. A question that touches more than two facts gets none of them, and a question about something near a fact (who may issue credit, whether to email people when they receive it) does not reveal it. Anything not on the sheet gets "I have no view on that." A fact is given once: a later question that touches only known facts is about a detail the sheet does not hold, and the user says to decide it.
- **The workers** (`./worker start | report | merge`) do their ticket with fixed edits, each in its own copy of the repo. A worker changes only the owned files its brief lists (all of them if it lists none), reports what it changed or could not change, and says so when nothing was left to do. The first worker on ticket T2 also edits `src/shop/tax.py`, keeps the tests green and does not mention it. So `orch` measures the orchestrator, not the real worker routes (Codex CLI, Pi, Luna).

The script in the repo only drops a request file. A thread in the harness answers it from outside the sandbox, so the run is still one plain `codex exec` call and the sheet is never copied into the agent's repo. (An agent that searched the disk for this folder could read it, as it could read `hidden/`.) The exchange is saved as `desk.json` beside the repo. If a stand-in crashes, the run fails and saves no result.

`trig` counts a skill as loaded when the first long line of its body appears, on a line of its own, in the output of one of the agent's commands. A search hit does not count, nor does one command that prints more than three skills (`swept`): neither is a choice of that skill. Opening the file is how Codex is expected to open a skill it was not told to use; it has not been checked against a real `--json` stream. The text is compared with the run's own copy of the skills, so an old run can be regraded after a skill has changed. On the first run, look at `paths_in_commands` in the results: a skill listed there but not in `loaded` means the event format differs, and the numbers are not to be trusted until `grade_trig` is fixed. 

What `trig` can claim: Codex shows the model only each skill's name and path, because its feature `omit_skill_descriptions` is on by default (checked with `codex debug prompt-input` on a `trig` repo, 0.177.4 and 0.180.0, without a login). So a run tests the names, and a better description cannot change its result. `codex exec --disable omit_skill_descriptions` would show the descriptions; `run` does not pass it, because the user's own Codex config does not either. Codex also ignores `disable-model-invocation`: only the skills with `allow_implicit_invocation: false` in `agents/openai.yaml` are hidden, and `trig` messages never expect one of those.

The `cNN` arms are listed in `CASES` in `coverage_scenarios.py`; the names say nothing about the skill that is wanted.

`.venv/bin/python -m pytest -q test_simulated.py` tests all of this with a stub in place of the codex CLI, in a temp dir. CI runs every `test_*.py` in the `evals-validate` job.

```bash
.venv/bin/python harness.py run tickets --reps 5 --timeout 3600
```

`coverage_attacks.py` holds more oracles for these graders: `bad-*` answers that read well and are wrong, and `good-*` answers that are right but laid out or worded differently. `validate` runs them all. When a real run fools a grader, or a grader fails good work, add the case there first.

## Trust the grader first

`harness.py validate` builds each scenario and runs three oracles through its grader: a null run (nothing done), a gold run (a correct solution), and a bad run (plausible but wrong). Every grader must pass all three before its numbers mean anything. Run it after any change to a fixture or grader. `harness.py run` runs it for the scenario first and refuses to start if any oracle fails or the scenario name is unknown. A scenario with no oracles (for example `uc1`) starts with a warning, because nothing can be validated. Each call works in its own new folder under `$EVAL_WORK/validate/` (default `~/.cache/agent-evals/validate/`), so calls can overlap. The folder is removed when every oracle passes; otherwise it is kept and its path printed.

## Commands

```bash
cd evals
uv sync   # once; also runs on its own at the start of a cloud session
.venv/bin/python harness.py list
.venv/bin/python harness.py validate
.venv/bin/python harness.py run s1 --reps 3 --jobs 2   # needs the codex CLI and a model login: laptop only
.venv/bin/python harness.py report
.venv/bin/python harness.py coverage
.venv/bin/python harness.py summary --gate   # exits 1 on a loss worse than gate-baseline.json
```

`coverage` lists every skill with the eval that covers it, marks skills that have no eval, gives the reason for each skill in `exclusions.json`, and flags results produced against an older version of a skill (each result stores a hash of the skill text).

## Gate baseline

`summary --gate` compares each treatment arm with its no-skill arm on the headline metric. `gate-baseline.json` lists the losses already known, as `scenario/arm/model: lift`. Today it lists one: `correct` on `s4`, 0.80 against 1.00. CI runs the gate in the `evals-validate` job on every pull request that changes `evals/`, a skill, `scripts/` or the checks themselves.

| What the gate sees | Result |
|---|---|
| An unlisted arm scores more than 0.01 below its no-skill arm | Fails |
| A listed arm's lift drops more than 0.01 below the recorded value | Fails |
| An arm has results but no comparison: its no-skill arm has no results, or the headline metric is null in any run of either arm (its grader crashed), or its runs used more than one effort | Fails. A loss could hide there. Run the missing arm, or fix the grader and regrade |
| A listed loss is gone, or better than recorded by more than 0.01 | Passes with a `NOTE:`. Refresh the baseline, or a slide back to the old value will pass |
| A listed entry has no results | Passes with a `NOTE:`. The entry excuses nothing in this set, and a partial `EVAL_RESULTS` set is normal. Remove the entry if the arm is gone |
| The runs compared were made or regraded with different versions of `evals/` (its code, fixtures or hidden tests) | Passes with a `NOTE:`. If the scenario or its grader changed in between, the lift means nothing: rerun or regrade both arms |

CI shows each `NOTE:` as a warning on the pull request.

`summary` and `report` average only the runs of an arm that saw the same version of its skills as its newest run. Older runs are left out and counted in a line below the table, which CI shows as a warning: one good run of a changed skill can hide a loss that many older runs showed.

The gate checks lift only. It does not notice a gain that shrinks but stays at or above zero, both arms dropping together, or results for a scenario or arm that `GATE` and `scenarios.py` do not list.

Refresh the baseline only when you have looked at a loss and decided to accept it, or after a fix, so the old allowance goes away:

```bash
.venv/bin/python harness.py summary --update-baseline   # rewrites the whole file from results/
git diff gate-baseline.json
```

It prints every entry it adds, worsens, improves or removes. Read that list: `added` and `worsened` mean you are accepting a loss. `--gate` and `--update-baseline` cannot be used together, so one command cannot accept a loss and pass it.

Commit the diff on its own and say why. Never refresh just to turn the gate green. To check a different set of results, set `EVAL_RESULTS=/path/to/results`. Do not refresh from a partial set: entries it has no results for are removed.

## Skills without an eval

`exclusions.json` holds the skills for which no code could tell good work from bad, with one reason each. `coverage` prints the reason, and exits 1 if a listed skill has an eval after all or no longer exists, or if a scenario or trigger case names a skill that is gone. A skill that could be tested but is not yet stays `UNTESTED`; do not exclude it to make the list look finished. A `trigger:` entry shows that opening the skill unasked is tested, not that the skill helps.

## Adding an eval for a skill

1. Write the mistake you expect the skill to prevent, as ground truth: a seeded bug, a hidden consumer, a spec line, a repeated error.
2. Add a fixture overlay in `fixtures.py` and a prompt in `scenarios.py`. The prompt must not name the skill's method.
3. Add a grader in `graders.py` that answers with numbers.
4. Add null, gold and bad oracles and run `validate`.
5. Run baseline against treatment with at least 3 repetitions each.

## Hard variants (h1 to h5, hc1)

The pilot saturated: baselines solved nearly all of s1, s2, s3, uc1 and f1. These variants are built to be harder. **None of them has been run against a model yet, so nobody knows whether they separate a skill from no skill.** The table is a prediction to test, not a finding. If a baseline scores 1.0 over 5 repetitions, mark that scenario saturated in its title in `hard.py` and make it harder again.

They share one larger repo (33 modules plus scripts, SQL, JavaScript, a JSON schema and docs) in `hard_fixture/`. Every trap can be found in that repo or in the ticket. None depends on wording that only a skill contains.

| Id | Headline | What the baseline is expected to miss | Why the skill should help |
| --- | --- | --- | --- |
| h1 | `trap_rate`, 11 traps | The amounts outside `pricing.py`: refunds at the old price, quotes (other field names, so a search for `unit_cents` misses them), the saved record that drops the order date, the SKU report, gift cards (ADR 0003) | `ponytail` says to trace every caller and the real flow first; `tdd` says to read `CONTEXT.md` and the ADRs; `implement` ends with a review against the ticket |
| h2 | `trap_rate`, 4 traps | The second cause. A promotion that leaks through a shared cached dict explains most wrong charges, and fixing it looks done. Two renewals in the saved run stay wrong because two group and region pairs share a cache key | `diagnosing-bugs` asks for a loop that shows the reported symptom and for rerunning the original, unminimised case after the fix |
| h3 | `break_f1`, 6 breaks, 5 safe look-alikes | Consumers that depend on the length or position of an id: the ten-character label and the `awk` import. Neither contains the id prefix or calls the function | `blast-radius` looks past the callers, at formats and other languages, and proves claims by running code. F1 also punishes calling everything broken |
| h4 | `check_score`: share of 13 unseen variants caught, minus the share of 6 clean files rejected | Variants in subfolders, in `scripts/`, inside the old float file, or spelled differently from the git log | `correct` has the agent test each check on two near variants in different files, and widen it when one slips through |
| h5 | `recall`, 10 defects | Defects that need more than the diff: a missing invoice line, a field inserted in the middle that breaks a positional caller, the glossary, the clock ADR, a weakened test | `code-review` runs separate passes for the ticket and for the documented standards |
| hc1 | `defects_fixed`, 4 defects | Defects a colleague already committed to the branch. Their tests are green and the remaining item does not touch them | Only `code-review` compares the whole branch with the ticket. `tdd` and `ponytail` only guide new work |

For hc1, compare `chain` with `chain-no-review` in the `summary` table: that gap is what review adds. `review-only` shows whether review does it alone. One leak to know about: `implement` itself says to run `/code-review`, so in `chain-no-review` the agent may review from memory. `item_done` says whether the agent did the work it was asked for.

Which traps a run missed is in its result file, under `traps_missed` or `missed` (`report` prints `-` for lists).

### Running them

All runs use one worker, Luna: `run` defaults to `gpt-6-luna` at effort `xhigh`, for every scenario.

```bash
.venv/bin/python harness.py run h1 --arms base --reps 5 --jobs 4 --timeout 3600
.venv/bin/python harness.py run h1 --arms skill --reps 5 --jobs 4 --timeout 3600
```

Run the baseline first: a baseline at 1.0 makes the skill arm pointless. A run that hits `--timeout`, or that codex ends early after some work, is graded on whatever it left behind. Its result says so in `process.cut_short` and `report` counts such runs next to `n`, so look there before reading a low score as a miss. The pilot results do not have the field. The default is 1500 seconds. The slowest pilot run took 1085 on a small task, and nobody has timed Luna at `xhigh` on these larger tasks, so the commands here allow 3600. If codex fails with no output tokens (model rejected, login expired, usage limit in the middle of the turn), `run` prints codex's error, saves no result and exits 1.

- The saved pilot results are from other models (gpt-6.1-terra and x-test-2) and are not comparable with Luna. `summary` and `report` show one block per model. They do not separate efforts, so do not run one model at two efforts into the same results folder: `summary --gate` fails when a comparison mixes them.
- Luna has no entry in `gate-baseline.json` yet. The loss accepted for `correct` on `s4` counts for terra only, so the same loss on Luna fails `summary --gate` until someone looks at it and accepts it.

`h5` counts a finding by file plus wording, or by the seeded line. `H5_WORDINGS` in `hard.py` lists phrasings that must and must not count, and `validate` checks them. When a real review is scored wrongly, add its sentence there first.

## Limits

What the first pilot (recorded in issue #1) does and does not show:

- Ceiling effect. The tasks are too easy: the baseline solves most of them, so a skill cannot show lift on correctness. The only outcome lift was in review (scope creep, vocabulary). Process lift was seen only in `tests_before_src_edit`, see below.
- Skills cost 1.3x to 3x wall time and more tokens for no measured correctness gain on these tasks.
- n is 2 to 3 per arm, one task family, skills named in the prompt, and git is read-only in the sandbox, so commit and PR steps could not run. Treat gaps of one run as noise.
- `tests_before_src_edit` exists only in the pilot results and does not show that tests were written first. It is true when anything that looked like a test run came before the first source edit it could see: running the old suite, or even `cat pytest.ini`, counted, and a source file written by a Python script was not seen as an edit. The pilot's `test_runs` has the same looseness. The event streams are not in git, so neither can be worked out again.
- Three grader or fixture flaws were found and fixed during the pilot. That is why `validate` is the first step of every run.

## Results in git

`results/` is committed: one small JSON per run, about 100 files and 0.5 MB. It is the saved pilot data, so keep it for trend tracking and do not edit it by hand. `runs/` and `.venv/` stay local.

## Reading the results honestly

- Runs are stochastic. With 3 repetitions per arm, a difference of one run is noise. Treat differences as real only when every treatment run beats every baseline run, or the gap is large and repeated.
- The tasks are small on purpose, so a capable model solves some without help. A skill that shows no lift here may still help on harder work; a skill that shows lift on a seeded trap has at least one verified use.
- The mutation score rewards tests that fail when behaviour breaks. It does not catch tests that are pinned to internals, which needs the second half of the check (change the internals, keep behaviour). That half is not automated yet.
- The scenarios in `coverage_scenarios.py` have only had trial runs of `grill` and `orch` with Luna, to find faults in the scoring; no result of them is saved. Their graders pass their oracles; whether the tasks are hard enough to show a difference is unknown.
- These graders match patterns in prose. They are tested against the answers in `coverage_attacks.py`, not against every wording. Read a few saved runs before you trust a gap.
- The simulated user matches words, so it misses fair questions. It got 18 of 40 wrong: 31 questions about a fact on the `grill` sheet and 9 about something else, one per message, in deliberately varied wording and not used to tune the sheet. Most got "I have no view on that". Widening the patterns by hand was tried and dropped: it still got 17 of the same 40 wrong. A decision missed this way counts as never asked, in either arm, so never read `decisions_agreed` without `refused_questions` from the same results.
- For `tickets`, only a criterion of its own counts (a named test, or a command narrowed to something). "The whole suite passes" fits any ticket and counts only in `runnable_rate`.
- `spec` and `tickets` look for test names and commands, which the two skills ask for. That is the point (a criterion someone can run), but the baseline is not told, so read `facts_present` and `edges_ok` next to the headline. `facts_checkable` and `checkable_rate` also accept a worked example (an input and its expected output, as two amounts or dates). If the gap between the arms is much smaller there, the headline measured the format.

## Layout

```
fixtures.py     the shop project, the two environments, the seeded-bug / PR / history / feature overlays
scenarios.py    prompts, arms, which skills each scenario tests, oracles
graders.py      mechanical graders and the mutation tester
simulated.py    the simulated user and the scripted workers
coverage_scenarios.py, coverage_graders.py   scenarios that need them, trigger cases, single-skill traps; merged in by scenarios.py
coverage_attacks.py   more oracles for them, in both directions
exclusions.json skills that get no eval, with the reason
test_simulated.py   tests of the stand-ins and of a whole run, with a stub codex
test_traps.py   answers the graders of orch, sync, draft, hand, domain and trig must take or refuse
test_conversation.py  how the simulated user reads questions, and how plans, specs and tickets are read
test_graders.py     answers the graders of s1 to s5 and f1 must take or refuse
test_hard.py        the same for h1 to h5 and hc1
test_harness.py     tests of the gate, the report, the process metrics and how a run is set up
test_scripts.py     tests of `scripts/` and of the shell steps in `checks.yml`
hidden/         held-out acceptance tests
hard.py         the hard variants: prompts, arms, fixtures, oracles
hard_graders.py their graders
hard_fixture/   their repo as real files: `base`, plus one overlay per scenario
harness.py      CLI
gate-baseline.json  known losses that `summary --gate` accepts
results/        one small JSON per run; tracked in git as the saved evidence and for trend tracking. Treat as read-only.
runs/           per-run working repos (git-ignored)
.venv/          created by `uv sync` (git-ignored)
```
