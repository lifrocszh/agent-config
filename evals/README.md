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
- Hidden breakage (blast radius): recall of the real breakages, false breakages, invented file paths, and whether a proof script fails loud on the branch.
- Repeated mistakes (`correct`): the check the agent builds is run against five freshly injected mistakes and one clean control. Detection rate and false positives.
- Review: recall of six seeded defects (two bugs, a spec miss, scope creep, a tautological test, a vocabulary clash).
- Process, from the event stream: wall time, tokens, commands, test runs, and whether tests ran before the first source edit.

## Clean room

Each run gets a fresh repo, an empty `HOME`, and a `CODEX_HOME` that holds only the login link. The baseline arm sees no user skills and no global instructions (checked: only Codex's four built-in skills show up). A treatment arm sees only the skills it names, copied into the repo's `.agents/skills/`. The sandbox is `workspace-write`, so an agent can only write inside its repo (and the uv cache). `.git` is read-only, so work stays in the working tree and the grader diffs against the `base` tag.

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

`coverage` lists every skill with the eval that covers it, marks skills that have no eval, and flags results produced against an older version of a skill (each result stores a hash of the skill text).

## Gate baseline

`summary --gate` compares each treatment arm with its no-skill arm on the headline metric. `gate-baseline.json` lists the losses already known, as `scenario/arm/model: lift`. Today it lists one: `correct` on `s4`, 0.80 against 1.00. CI runs the gate in the `evals-validate` job on every pull request that changes `evals/`.

| What the gate sees | Result |
|---|---|
| An unlisted arm scores more than 0.01 below its no-skill arm | Fails |
| A listed arm's lift drops more than 0.01 below the recorded value | Fails |
| An arm has results but no comparison: its no-skill arm has no results, or the headline metric is null in every run of either arm | Fails. A loss could hide there. Run the missing arm, or add a run that gets a score |
| A listed loss is gone, or better than recorded by more than 0.01 | Passes with a `NOTE:`. Refresh the baseline, or a slide back to the old value will pass |
| A listed entry has no results | Passes with a `NOTE:`. The entry excuses nothing in this set, and a partial `EVAL_RESULTS` set is normal. Remove the entry if the arm is gone |

CI shows each `NOTE:` as a warning on the pull request.

The gate checks lift only. It does not notice a gain that shrinks but stays at or above zero, both arms dropping together, null scores in an arm that has other scored runs, or results for a scenario or arm that `GATE` and `scenarios.py` do not list.

Refresh the baseline only when you have looked at a loss and decided to accept it, or after a fix, so the old allowance goes away:

```bash
.venv/bin/python harness.py summary --update-baseline   # rewrites the whole file from results/
git diff gate-baseline.json
```

It prints every entry it adds, worsens, improves or removes. Read that list: `added` and `worsened` mean you are accepting a loss. `--gate` and `--update-baseline` cannot be used together, so one command cannot accept a loss and pass it.

Commit the diff on its own and say why. Never refresh just to turn the gate green. To check a different set of results, set `EVAL_RESULTS=/path/to/results`. Do not refresh from a partial set: entries it has no results for are removed.

## Adding an eval for a skill

1. Write the mistake you expect the skill to prevent, as ground truth: a seeded bug, a hidden consumer, a spec line, a repeated error.
2. Add a fixture overlay in `fixtures.py` and a prompt in `scenarios.py`. The prompt must not name the skill's method.
3. Add a grader in `graders.py` that answers with numbers.
4. Add null, gold and bad oracles and run `validate`.
5. Run baseline against treatment with at least 3 repetitions each.

## Limits

What the first pilot (recorded in issue #1) does and does not show:

- Ceiling effect. The tasks are too easy: the baseline solves most of them, so a skill cannot show lift on correctness. The only outcome lift was in review (scope creep, vocabulary). Process lift is real: tests ran first.
- Skills cost 1.3x to 3x wall time and more tokens for no measured correctness gain on these tasks.
- n is 2 to 3 per arm, one task family, skills named in the prompt, and git is read-only in the sandbox, so commit and PR steps could not run. Treat gaps of one run as noise.
- Three grader or fixture flaws were found and fixed during the pilot. That is why `validate` is the first step of every run.

## Results in git

`results/` is committed: one small JSON per run, about 100 files and 0.5 MB. It is the saved pilot data, so keep it for trend tracking and do not edit it by hand. `runs/` and `.venv/` stay local.

## Reading the results honestly

- Runs are stochastic. With 3 repetitions per arm, a difference of one run is noise. Treat differences as real only when every treatment run beats every baseline run, or the gap is large and repeated.
- The tasks are small on purpose, so a capable model solves some without help. A skill that shows no lift here may still help on harder work; a skill that shows lift on a seeded trap has at least one verified use.
- The mutation score rewards tests that fail when behaviour breaks. It does not catch tests that are pinned to internals, which needs the second half of the check (change the internals, keep behaviour). That half is not automated yet.
- Not covered: parallel orchestration (`task-orchestrator` with workers), skill triggering by description (the treatment prompt names the skills), and anything needing the user in the loop (`grilling`, `to-spec`, `to-tickets`).

## Layout

```
fixtures.py     the shop project, the two environments, the seeded-bug / PR / history / feature overlays
scenarios.py    prompts, arms, which skills each scenario tests, oracles
graders.py      mechanical graders and the mutation tester
hidden/         held-out acceptance tests
harness.py      CLI
gate-baseline.json  known losses that `summary --gate` accepts
results/        one small JSON per run; tracked in git as the saved evidence and for trend tracking. Treat as read-only.
runs/           per-run working repos (git-ignored)
.venv/          created by `uv sync` (git-ignored)
```
