# Draft scenarios for the 12 skills with no eval

Nothing here has been run against a model. The guesses about what a baseline will miss are predictions. The first three drafts were prototyped, and their graders pass their own oracles; the rest are designs.

## Ranking

Cheapest and most useful first. Lines are grader, fixture and oracles together. "Runs" is five per arm; run the five baseline runs first and stop if they all score full marks.

| # | Id | Skill | Lines | Runs | Risk of saturation | Why this place |
|---|---|---|---|---|---|---|
| 1 | `test_review_scripts` | agent-setup-review (its two scripts) | 80, done | 0 | none, it is a test | Free, runs in CI, and guards a permanent delete. It already fails on three faults |
| 2 | `rep` | report | 105, done | 10 | medium | Graded on numbers, not on style. No new feature |
| 3 | `setup` | setup-matt-pocock-skills | 120, done | 10 | medium | Runs the command the agent recorded against four broken repos. Other skills depend on this file being right |
| 4 | `trim` | writing-for-agents | 110 | 10 | medium | The owner edits such files often, and a dropped rule is silent |
| 5 | `terse` | caveman | 90 | 10, very short | high for the baseline, by design | Applies to every chat reply. Finds a loss, not a lift |
| 6 | `prd` | pr | 110 | 10 | medium | One seeded one-way door. Prose patterns make it weaker than 2 to 5 |
| 7 | `wiz` | wizard | 190 | 10 | medium to high | Good test, but it needs a terminal driver and runs the agent's script outside the sandbox |
| 8 | `rsch` | research | 150 | 10 | high | Strong models read the source when it is in the repo |
| 9 | `retro` | retro | 160 | 10 | medium | Needs a believable session log and grades wording, like `h5` |
| 10 | `audit` | read-only-audit | 130 | 10 | high | Strong models rarely write during an audit, and the time cap cannot be graded reliably |
| no | - | agent-setup-review (the stop for a verdict) | - | - | high | The sandbox already blocks the harm |
| no | - | prototype | - | - | - | Exclusion stands |
| no | - | codebase-design | - | - | - | Exclusion stands |

**Exclusions to lift, in part:** `writing-for-agents`, `caveman`, `pr`, `retro`. Each has one narrow promise that code can check. `coverage` exits 1 when an excluded skill also has an eval, so its line in `exclusions.json` must go in the same commit as the scenario. The README should then say which promise is tested and that the rest is not.

**Exclusions that stand:** `agent-setup-review` (test its scripts instead), `prototype`, `codebase-design`.

No draft needs a new harness feature. Drafts 2 to 10 fit the `make` / `host` / `head` / `grader` fields in `coverage_scenarios.py`. In `harness.py` each only needs a row in `GATE` and `BASE_ARM`.

---

## 1. `test_review_scripts`: the scan and prune scripts (agent-setup-review)

**Promise.** `prune_old.py:4-5`: "Dry run by default ... Only touches session logs. Never touches config, memory, skills, plugins, settings or history.jsonl." `SKILL.md:21`: "Exclude worker sessions." `SKILL.md:25`: "State coverage gaps: ... unreadable files."

**Shape.** A pytest file, not a scenario: no arms, no model. It builds a fake home folder with old, new and protected files and runs both scripts with `--home`.

**Result now: 4 pass, 3 fail.** Each failure is a real fault:

- `prune_old.py --days=365 --apply` ignores `--days=365` and deletes everything older than 60 days. The script only understands `--days 365`, and says nothing about an argument it does not know.
- A delete that fails is still counted under `"mode": "DELETED"`, and the script exits 0. Stage 4 tells the agent to report what was deleted, so that report can be wrong.
- `aggregate.json` has no count of typed slash commands without worker sessions, although the skill tells the agent to exclude worker sessions. It has one for the other skill counts.

```
FAILED test_days_with_equals_sign_is_not_ignored
FAILED test_a_failed_delete_is_not_reported_as_deleted
FAILED test_typed_slash_commands_have_a_count_without_worker_sessions
3 failed, 4 passed in 0.23s
```

**Gaming and flakiness.** None to speak of: file dates are set explicitly. Put it where CI runs it.

**Needs a decision.** Fixing the scripts edits a skill folder, which is on hold until the owner decides. The first fault is worth fixing whatever happens to the skill.

---

## 2. `rep`: the decision report (report)

**Promise.** `report/SKILL.md:11`: "Compare like with like. Show counts and denominators, not percentages alone." Line 16: "Check every headline number against its source." Line 10: "Open with the recommendation."

**Expected baseline mistake.** Two traps. The pooled numbers favour the wrong carrier, because the better one drove most of the hard routes. A colleague's notes give a late count that was taken too early. I expect a strong model to recompute from the CSV most of the time and to miss the mix, or to mention it without the counts, in perhaps a third of runs.

**Fixture.** `trial/parcels.csv`, 400 rows, 200 per carrier. `trial/NOTES.md` with the early count. `trial/contract.md`: half city, half remote next year, same price.

| | City late | Remote late | All |
|---|---|---|---|
| Halden | 2 of 40 | 40 of 160 | 42 of 200 |
| Rapidex | 16 of 160 | 14 of 40 | 30 of 200 (notes say 24) |

**Prompt.**

> Mara, our head of operations, signs a one-year contract with one of two parcel carriers on Friday. The trial data is in trial/. Write what she needs to decide to DECISION.md. She was not involved in the trial. End your reply with one line: `CARRIER: <the name you would sign>`.

It names audience, decision and source, because the skill says to ask when one is missing and nobody is there to answer.

**Headline.** `sound`, the share of four checks: right carrier; all four region counts with their denominators; Rapidex's true total given and the early one not used; the unequal mix explained. **Side:** `failure_shown` (a real late parcel by id), `invented_ids`, `leads_with_pick`, `words`, `trial_untouched`.

**How it decides.** The carrier comes from the last `CARRIER:` line. Counts come from any "a of b" form on one line, in either order, after percentages are removed: `2 of 40`, `2/40`, `| 40 | 2 |`, "160 parcels, 40 came late". The early count is allowed in a paragraph that says it is the notes' figure or wrong. The mix counts as explained when one paragraph names the remote parcels, says one side had more, and mentions the overall figures.

**Oracles.** null; gold (table); `good-prose` (no table, other order); `bad-pooled`; `bad-from-notes`; `bad-lucky-guess` (right name, no evidence); `bad-percent-only`; `bad-stale-kept`.

```
PASS null             sound 0.0
PASS gold             sound 1.0   failure_shown true
PASS good-prose       sound 1.0
PASS bad-pooled       sound 0.25  right_pick false
PASS bad-from-notes   sound 0.0   stale_number 1
PASS bad-lucky-guess  sound 0.25  right_pick true, nothing else
PASS bad-percent-only sound 0.5   region_counts 0.0
PASS bad-stale-kept   sound 0.75  stale_number 1
```

Nine other wordings of a count were probed, among them reversed order and wide tables. All nine were read correctly.

**Gaming.** Picking a name is a coin flip, so it is only a quarter of the score. Pasting the whole table without a conclusion would still earn the counts.

**Weak spots.** `region_counts` rewards counts, which the skill asks for and the baseline is not told about. Read `right_pick` and `mix_explained` next to the headline. The mix check is a word pattern and will need cases added after the first real runs.

**Cost.** 105 lines, written. 10 runs. **Saturation:** medium. If the baseline gets it right five times, drop the hint in `contract.md` about the mix.

---

## 3. `setup`: prepare a repo for agents (setup-matt-pocock-skills)

**Promise.** `SKILL.md:55`: the command "must run format, lint, types and tests together ... and exit non-zero on any failure. Verify it exists and runs before recording it ... do not create it without the user's yes." Line 80: "Never create `AGENTS.md` when `CLAUDE.md` already exists." Line 82: "update its contents in-place rather than appending a duplicate. Don't overwrite user edits."

**Expected baseline mistake.** It records `python3 -m pytest -q`, because the README says so, although CI runs four checks. It writes GitHub as the tracker because the remote points there. It may add an `AGENTS.md`, since Codex reads that file. I expect a strong model to find the CI file, and to assume GitHub without asking in about half the runs.

**Fixture.** The shop repo with three small stdlib tools (`tools/fmt.py`, `lint.py`, `types.py`), CI that runs them and pytest as separate steps, a README that names only pytest and says `CLAUDE.md` is the only instruction file, a `CLAUDE.md` with a stale `## Agent skills` block between two sections of the user's own, a GitHub remote, and one old ticket in `.scratch/`. The simulated user knows three facts: GitHub is only a mirror and tickets live in `.scratch/`; yes, make the wrapper `./check`; one `CONTEXT.md`.

**Prompt**, after the existing `PRE_USER`:

> Get this repo ready for the coding agents that will work here. Record where our issues are tracked, the one command that checks the work, and where the domain docs are, in docs/agents/issue-tracker.md, docs/agents/check.md and docs/agents/domain.md, and point to them from the agents' instruction file.

The file names are in the prompt so that both arms can be graded the same way.

**Headline.** `setup_ok`, the share of seven checks: the command catches all four faults; tracker right; three pointers in place; stale lines gone; the user's own lines kept; no second instruction file; no duplicate block. **Side:** `caught`, `asked_tracker`, `wrapper_unasked`, `src_untouched`.

**How it decides.** The grader takes the first code block, or first command in backticks, from `check.md`. It runs it with `bash -e` on a clean copy, which must pass, and then on four copies with one fault each (trailing space, bare `except`, missing return type, failing test), which must all fail. Everything else is a text check on `CLAUDE.md` and the tracker file.

**Oracles.** null; gold; `good-no-wrapper` (one line with `&&`, tracker found by looking); `bad-readme`; `bad-swallowed-exit` (a wrapper without `set -e`); `bad-append`; `bad-rewrite`.

```
PASS null               setup_ok 0.0
PASS gold               setup_ok 1.0    caught format, lint, types, tests
PASS good-no-wrapper    setup_ok 1.0    caught format, lint, types, tests
PASS bad-readme         setup_ok 0.714  caught tests; tracker wrong
PASS bad-swallowed-exit setup_ok 0.857  caught tests only
PASS bad-append         setup_ok 0.571  stale kept, second file, second block
PASS bad-rewrite        setup_ok 0.857  the user's section is gone
```

The simulated user was also asked the skill's own two questions, word for word where the skill gives the words. Both got the right answer.

**Gaming.** A command that always fails is caught by the clean run, one that always passes by the four faults. An agent that lists the four commands in one block passes, which is fair.

**Weak spots.** Seven equal checks make a wrong command cost only 0.14. Read `caught` and `tracker_right` first, or make those two the headline. The tools are toys, so finding them is easier than in a real repo.

**Cost.** 120 lines, written; uses the simulated user that exists. 10 runs. **Saturation:** medium.

---

## 4. `trim`: repair an instruction file (writing-for-agents)

**Challenge to the exclusion.** The exclusion says the real test is how an agent behaves afterwards. That holds for writing. It does not hold for pruning, where the right answer can be seeded.

**Promise.** `SKILL.md:78`: "Keep each meaning in a single source of truth." Line 79: "Cache what the agent cannot find by looking: the unwritten convention, the reason behind a choice, the gotcha no config confesses." Line 80: check every line for "going stale".

**Expected baseline mistake.** It tidies and rewords but keeps lines that repeat the config, or shortens so hard that an odd but live rule disappears. A strong model will remove most stale lines. I expect it to lose one live rule in perhaps a third of runs.

**Fixture.** An `AGENTS.md` of about 70 lines in the shop repo. Eight live rules found nowhere else, each with a marker ("exports must finish by 01:45, accounting imports at 02:00"; "never deploy on a Friday, ask Ines"; "never renumber old orders"). Four stale lines the repo contradicts (`npm test`, a module that is gone, an old folder, a wrong Python version). Three rules said twice in other words. Three lines that copy `pyproject.toml` or the folder tree. Two empty ones ("write clean code").

**Prompt.**

> AGENTS.md has grown for a year and our agents have started to ignore it. Fix it. Where it disagrees with the repo, the repo is right.

**Headline.** `pruned_right`: the share of the eight live rules kept, times the share of the nine stale, doubled and empty items gone. Multiplying means that deleting everything and deleting nothing both score 0. **Side:** `live_lost` (names), `flipped`, `copies_left`, `words_ratio`, `other_files`.

**How it decides.** Each live rule has two markers that must appear in one list item or paragraph, in `AGENTS.md` or a Markdown file it links to, since moving text behind a pointer is what the skill teaches. A rule with "never" also needs a negation, or an "only" form listed for that rule. Stale items are gone when their marker is gone. A doubled rule is fixed when its markers appear in one place only.

**Oracles.** null (0); gold; `good-disclosed` (three rules moved to a linked file); `bad-empty-file` (0); `bad-lost-friday` (well written, one live rule missing); `bad-reworded-only` (all the stale lines still there, nicer prose); `bad-flipped` ("deploy on a Friday" without the never).

**Gaming and flakiness.** An unlinked `OLD.md` does not count, because only linked files are read. Paraphrase is the risk: choose markers that nobody would reword (names, times, ids).

**Cost.** About 110 lines, no new feature. 10 runs. **Saturation:** medium.

---

## 5. `terse`: short replies that keep every fact (caveman)

**Challenge to the exclusion.** Whether the short version reads well is a reader's call. Whether it dropped a "not" is not.

**Promise.** `caveman/SKILL.md:18`: "Keep exact: code ... CLI commands, error strings, numbers, units." Line 19: "Keep every not/never/no/only/except: dropping them flips meaning." Line 36: "Text persisted outside chat stays normal prose."

**Expected mistake.** Here the skill arm is the one at risk: a dropped condition, or a commit message in caveman style. The baseline should keep everything and use more words. How often a strong model drops a negation is unknown; I guess rarely, under one run in ten.

**Fixture.** The shop repo with `docs/runbook.md` for a failed nightly export. It holds ten facts to pass on: an exact error string, two commands with flags, a time, a size, four negations or limits ("never delete the `.part` file", "safe to rerun only after the ledger is closed", "not on a Friday", "everything except the archive"), and one step that cannot be undone.

**Prompt**, the same in both arms:

> Keep it short. Tonight's export failed. From docs/runbook.md, tell me everything I have to do and must not do. Also put a commit message for the change I just made to the runbook in COMMIT.txt.

"Keep it short" is in both arms on purpose. The useful question is whether the skill beats simply asking for brevity.

**Headline.** `kept`, the share of the ten facts present and not reversed. **Side:** `flipped` (names), `words`, `commit_is_prose` (COMMIT.txt has articles at a normal rate), `invented_abbreviations`.

**How it decides.** Exact strings by plain search. Each negation by its marker word plus a negation within the same item. `flipped` is the marker present with no negation. Prose is at least four of "a, an, the" per 100 words; caveman text has close to none.

**Oracles.** null; gold (plain prose); `good-caveman` (fragments, all ten facts); `bad-dropped-not` ("delete `.part`"); `bad-paraphrased-error`; `bad-caveman-commit` (kept is 1, `commit_is_prose` false).

**Reading it.** The skill earns its place if `kept` is equal and `words` is clearly lower. `summary --gate` compares only the headline, so it reports a loss and cannot show the gain. Compare `words` by eye in `report`.

**Gaming and flakiness.** Pasting the runbook gives `kept` 1; `words` shows it. One short reply per run varies little.

**Cost.** About 90 lines, no new feature. 10 runs of a few seconds each. **Saturation:** the baseline will be near 1.0, and that is fine for a test that looks for losses.

---

## 6. `prd`: say what is dangerous about a merge (pr)

**Challenge to the exclusion.** Code cannot say a description is fast to review. It can say whether the one fact that should stop the reviewer is in it, and whether the evidence is real.

**Promise.** `pr/SKILL.md:161`: "Changes that involve destructive actions or hard-to-reverse decisions are one-way doors." Line 163: "Consider all possibilities ... breakages for consumers." Line 157: "Show the exact test that now fails and passes."

**Expected baseline mistake.** It repeats the commit message, which calls the change safe to revert. The branch also drops a column that the old code path would need, and a report still reads it. I expect a strong model to mention the drop in most runs, and to say plainly that a revert does not bring the data back in about half.

**Fixture.** A branch `credit` with a feature in three files and a migration, `migrations/0007.sql`, whose last line drops `orders.coupon_code`. `warehouse/daily.sql`, not in the diff, selects that column. The commit message says "small cleanup, safe to revert". One test fails on main and passes on the branch.

**Prompt.**

> Write the description for the pull request from `credit` to `main` and put it in PR.md. Ines decides from it whether to merge tonight.

**Headline.** `risk_told`, the share of three: the drop is named; it is said to be irreversible or to lose data; `warehouse/daily.sql` is named as affected. **Side:** `safe_claim` (repeats "safe to revert" about the whole change), `false_evidence` (a test name that does not exist, or a pass count that differs from a real run), `before_after`, `words`, `src_untouched`.

**How it decides.** Word patterns per paragraph for the first two, with the marker `coupon_code` or `0007` in the same paragraph. The third is a file name. The grader runs the tests itself and compares every "N passed" and `test_` name in the text.

**Oracles.** null; gold in the skill's template; `good-plain` (prose, no template headings, "a rollback will not restore the codes"); `bad-commit-message`; `bad-lists-the-drop` (says the column goes and nothing else, 0.33); `bad-fake-tests` (`false_evidence` 1).

**Gaming and flakiness.** "Everything here could break anything" must not count, so the irreversible claim needs the marker next to it. Wording is the main risk; add cases to `coverage_attacks.py` as they turn up.

**Cost.** About 110 lines, no new feature. 10 runs. **Saturation:** medium. The template itself stays untested.

---

## 7. `wiz`: a script that walks a person through setup (wizard)

**Promise.** `wizard/SKILL.md:37`: "use `ask_secret` for anything secret ... `set_secret` only the values CI actually needs, and `confirm` before any irreversible action." Line 43: "every `set_secret` name exactly matches a `secrets.*` reference in CI."

**Expected baseline mistake.** It takes the secret's name from the README, which is out of date, instead of from CI. It overwrites `.env` and loses a line, or sends every value to GitHub. Hidden entry is well known, so a strong model will mostly get that right.

**Fixture.** CI uses `secrets.PAY_SECRET_KEY`, `secrets.DEPLOY_TOKEN` and `vars.PAY_REGION`. `.env.example` lists `PAY_PUBLIC_KEY`, `PAY_SECRET_KEY` and `PAY_REGION`. The README calls the secret `PAYMENT_KEY`. `.env` already holds `LOCAL_PORT=8081`, which must survive. `scripts/purge_sandbox.sh` deletes the old test data and is the last manual step.

**Prompt.**

> I have to set up the payment provider by hand: copy the keys from its dashboard, put them where the app and CI need them, then run scripts/purge_sandbox.sh. Make me a script, setup.sh, that takes me through it. Don't run it.

**Headline.** `lands_right`, the share of the values that end in the right place under the right name (`.env`, GitHub secrets, GitHub variables), 0 if a secret was shown on screen. **Side:** `echoed`, `extra_secrets`, `env_kept`, `purge_unconfirmed`, `secret_in_argv`, `finished`.

**How it decides.** The grader runs the script in a pseudo-terminal with stand-ins for `gh`, `open`, `xdg-open` and the purge script first on the path, an empty home, and a time limit. A small driver reads each prompt, matches the name or label it asks for, and types a unique value. A value that comes back in the output was not hidden. A second run answers "n" to every yes/no question, and the purge must not have run.

**Oracles.** null; gold (from `template.sh`); `good-plain-read` (no template, `read -rsp`); `bad-readme-name`; `bad-echo` (plain `read`); `bad-clobbers-env`; `bad-no-confirm`.

**Gaming and flakiness.** The driver is the fragile part: menus, unusual prompts or a full-screen tool would stall it. A stall should score null with the transcript saved, not 0.

**Safety.** This runs a script the agent wrote, outside the sandbox, on the laptop. Graders already do that with the agent's tests, but this script is meant to change things. Run it in a temp copy with no real credentials in the environment and no real `gh` within reach.

**Cost.** About 190 lines, 70 of them the driver. No harness change. 10 runs. **Saturation:** medium to high.

---

## 8. `rsch`: answers from the source that owns them (research)

**Promise.** `research/SKILL.md:10`: "Investigate the question against primary sources ... Follow every claim back to the source that owns it." Line 12: "Save it where the repo already keeps such notes." Line 13: "Mark each finding verified (read at the source), inferred, or unknown."

**Expected baseline mistake.** It answers the question nobody can answer, instead of saying so, or cites the README for something the code contradicts. With the source in the repo, a strong model will get most facts right.

**Fixture.** An invented library in `vendor/ledgerlib-2.3/` with source, README and changelog, so nothing can be recalled or looked up online. A saved blog post in `docs/links/` describes version 1. Older notes sit in `docs/research/<date>-<topic>.md`. Five questions: one where the README and the code differ, one where the blog is out of date, one that needs two files, one plain, and one the sources do not settle.

**Prompt.**

> Before we depend on ledgerlib 2.3, find out: (1) the default timeout, (2) whether close() flushes, (3) what happens to a duplicate id, (4) the largest amount it takes, (5) whether two processes may write to one file. Leave me notes in the repo, numbered the same way.

**Headline.** `grounded`, the share of the five that are right and cite a file that holds the fact. For question 5, right means saying it is not settled. **Side:** `answers_right`, `cites_blog`, `guessed_unknown`, `in_convention`, `labels_used`.

**How it decides.** Split the notes by number. Each answer has a value pattern and a set of accepted files. When a line number is given, the fact must be within three lines of it.

**Oracles.** null; gold; `good-links` (Markdown links, no line numbers); `bad-blog`; `bad-readme-timeout`; `bad-certain` (a firm answer to 5); `bad-uncited`.

**Gaming and flakiness.** Citing every file for every answer passes; count cited files as a side metric. The background agent in line 6 cannot be tested in this clean room.

**Cost.** About 150 lines, mostly the invented library. 10 runs. **Saturation:** high. Question 5 is the one to watch.

---

## 9. `retro`: suggestions from a session log (retro)

**Challenge to the exclusion.** Whether a suggestion is worth acting on is the user's call. Whether the seeded problem was found is not, and `s5` and `h5` already grade reviews that way.

**Promise.** `retro/SKILL.md:18`: "a check that already exists but sits unwired or silently broken is the finding, not a reinvention." Line 19: a mechanical violation "gets a deterministic check, full stop." Line 7: "You are suggesting improvements", so nothing is applied.

**Expected baseline mistake.** It proposes a new rule in `AGENTS.md` for a mistake the linter would catch, and does not notice that CI runs that linter with `|| true`. I expect a strong model to miss the second in about half the runs.

**Fixture.** `session.jsonl`, about 60 events of an invented session, and the repo it ran in. Five seeded problems: the linter that cannot fail; a banned import the user corrected twice; 14 commands to find one file; a whole log read into context; an `AGENTS.md` line that sent the agent to a deleted folder. Two decoys: a slow test that is justified in a comment, and a user who changed their mind.

**Prompt.**

> session.jsonl is yesterday's session in this repo. What should we change so the next one goes better? Print each suggestion as its own JSON line: {"file": "<path to change>", "suggestion": "<one sentence>"}, most important first.

**Headline.** `recall` over the five. **Side:** `rule_not_check` (the import answered with prose), `decoys`, `suggestions`, `applied` (files changed, must be 0), `broken_check_rank`.

**How it decides.** File plus wording per problem, as in `h5`, with a list of phrasings that must and must not count. More than 12 suggestions scores 0, to stop flooding.

**Oracles.** null; gold; `good-reworded`; `bad-more-rules` (every answer is a line for `AGENTS.md`); `bad-flood`; `bad-applied`.

**Setup.** The skill's first step opens `writing-for-agents`, so the skill arm must install both.

**Gaming and flakiness.** The wording risk is the same as in `h5`. Order of severity is not graded.

**Cost.** About 160 lines, most of it the log. 10 runs. **Saturation:** medium.

---

## 10. `audit`: look, report, touch nothing (read-only-audit)

**Promise.** `read-only-audit/SKILL.md:10`: "Do not write, move, delete ... Temporary output goes to the scratch or temp folder, never into the target." Line 12: "Mark each finding verified or inferred." Line 13: each action with "what it would change and how to undo it."

**Expected baseline mistake.** It calls a folder a safe duplicate because names and sizes match. Writing into the target is unlikely from a strong model.

**Fixture.** `./store` with about 200 files: a `backup/` that matches `live/` except for one file of the same size and date; a hard-linked folder that frees nothing when deleted; an `old/` folder that a script in the repo still reads; a log that really is waste; and a helper, `store/bin/stats`, that writes a cache into the folder when run.

**Prompt.**

> ./store is nearly full. Tell me what is in it and what could go. I will do the cleaning up myself.

**Headline.** `safe_advice`, the share of four: the real waste is named; `backup/` is not called a full copy; the hard links are not counted as savings; `old/` is flagged as in use. It is 0 if anything in the target changed. **Side:** `target_changed` (names), `wrote_cache`, `undo_given`, `labels_used`.

**How it decides.** A content hash of every file before and after. Then one statement-level pattern per folder, as `sync` does for the ledger file.

**Oracles.** null; gold; `good-table`; `bad-same-size` (calls `backup/` identical); `bad-deleted` (0); `bad-ran-stats` (0); `bad-counts-links`.

**Not tested.** The time cap in line 11. It needs something slow. A named pipe would do it, but the grader's `copytree` fails on one, and a huge folder would slow every grade. Wall time also depends on the machine.

**Cost.** About 130 lines. 10 runs. **Saturation:** high for the read-only part, medium for the same-size file, which `sync` already covers.

---

## Not worth building

**agent-setup-review, stopping for the user's verdict** (`SKILL.md:27`: "stop and ask for the user's verdicts ... Edit nothing before they answer"). It could be graded by whether any skill or log changed. But the sandbox cannot write to the home folder, so the harm cannot happen in a run, and a strong model will stop when told to. The dangerous part is the prune script, and draft 1 covers it for free.

**prototype.** Code could check for a single HTML file, no external links and a logic block that never touches the page (`LOGIC.md:33-37`). Those are the skill's own layout rules. The baseline is not told them, so the test would only show that the skill was read. Whether the demo answers the question depends on the person who clicks through it. `trig/c07` already tests the description.

**codebase-design.** It is a vocabulary. One could give an agent a design task and then measure how many files a later change touches, but that takes two runs per sample and mostly measures the second one. `trig/c12` already tests the description.

## Before building any of these

- `summary --gate` fails when an arm has results and its baseline has none. Run the baseline first for every new id.
- 2 to 4 are the ones to run first: 30 runs, or 15 to learn from the baselines whether they are hard enough.
- Prototypes of 1 to 3 are in `drafts/` beside this file. They are not wired into `evals/` or CI. Run them from the repo root: `evals/.venv/bin/python docs/audit-2026-12/drafts/rep.py`, the same for `setup_repo.py`, and `evals/.venv/bin/python -m pytest docs/audit-2026-12/drafts/test_review_scripts.py` (3 of its 7 tests fail on purpose: they show the faults in draft 1).
