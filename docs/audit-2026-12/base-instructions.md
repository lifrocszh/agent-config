# Base instructions and skill coupling

Audited at 2b31a69. Read-only: no repo file changed. "Verified" means read in the file or run; "inferred" is marked. The Codex and Pi facts come from reading the published packages (@openai/codex 0.180.0 linux-x64, @earendil-works/pi-coding-agent 1.12.0), not from running them.

## Main findings

The findings about how skills connect are C1 to C12 in `skills.md`. Two belong here:

1. **`.claude/CLAUDE.md` sends cloud agents to work that no longer exists.** No open issue has the label `cloud-ok`. Open are #1 and #7 (neither label) and #5, #6, #12, #13, #14 (`local-only`). Line 8 asks for the issue 7 skill text, which merged in #27.
2. **The skill lint misses the dangling references it was written for.** See "What check-skills.py catches".

## CLAUDE.md (AGENTS.md is a symlink to it), 100 words

How it arrives: `setup-links.sh` links it for Claude, Codex and Pi. `setup-links.ps1` copies it for Claude and Codex only, so it goes stale until rerun and Pi on Windows gets nothing. A cloud session on another repo does not get it. A cloud session on this repo gets it as the project file, but the two skills it names are not installed there.

| Line | Rule | Finding | Recommend | Confidence |
|---|---|---|---|---|
| 3a | In chat, reply with `caveman` | A preference no model would follow unprompted. Unlike line 4 it does not exempt workers, while `task-orchestrator:56` does. In the cloud the skill is not installed. | Keep; merge the worker exemption from line 4 so it covers both | High |
| 3b | Plain prose for reports, summaries, documents, teaching, research | `caveman` "Boundaries" already covers saved text. This line adds reports, teaching and findings given in chat, which the skill does not. | Keep. The two do not conflict | High |
| 4a | `ponytail` at `full` for interactive coding | "at `full`" repeats the skill's own default. The description already triggers on every coding task, so the line mostly adds certainty. Pilot, uc1, n=2 per arm: 13 lines added with the chain, 18.5 without ponytail, 19 with no skills. No correctness change. | Rewrite: drop "at `full` unless I say otherwise" | Medium |
| 4b | Delegated workers do not get it | A Codex or Pi worker loads the same file and skills, and can only obey if it knows it is a worker. The `task-orchestrator` brief template says "no persona styling" but does not mention ponytail. `config.wsl.toml` also holds trusted hashes for a separate `ponytail@ponytail` plugin with a `subagent_start` hook. If that plugin is active, workers on WSL do get ponytail (inferred). | Merge with 3a; check the plugin on WSL | Medium |
| 5 | Never send, post or publish a message; draft it | Safety rule. The Codex config is `approval_policy = "never"` with full access, so there this sentence is the only barrier. `draft-only-messages` repeats it with detail. Unclear at the edge: `to-spec` and `to-tickets` publish issues, `implement` and `pr` open PRs, `.claude/CLAUDE.md:12` orders a PR. | Keep; rewrite to say whether a PR or issue the user asked for counts as a message | High on keep, medium on wording |
| 6 | Never delete recursively or in bulk without listing targets and a yes | Safety rule, same reason. `sync-machines` and `agent-setup-review` are consistent with it. Read literally it also covers an agent's own temp files and worktrees, which `implement:21` ("clean up worktrees") and `agent-config-pr-review:53` (`git worktree remove --force`) remove without asking. | Keep. Your call whether to exempt what the agent itself created in that session | High on keep |
| 7 | Brave, not Chrome | A model cannot guess it. The WSL Playwright config already points at a Brave launcher. Cannot hold in the cloud, where only Chromium is installed. | Keep; add "on my machines" | High |
| 8 | Give the exact command | Current models mostly do this unprompted. It costs 11 words. No eval covers it. | Remove first if you want the file shorter; harmless otherwise | Low |

Nothing in the file is outdated in the sense of coaching a weak model. The gain is in wording, not length.

## .claude/CLAUDE.md, 317 words

| Line | Rule or claim | Finding | Recommend | Confidence |
|---|---|---|---|---|
| 3 | `home/` mirrors the home directory; nothing links it in the cloud | True. It does not say what to do about the two skills the base file names. | Keep; add "read `caveman` and `ponytail` from `home/.claude/skills`" | High |
| 7a | Work from issues; #1 is the epic; label meanings | True, but no `cloud-ok` issue is open. | Rewrite: say what to do when none is open | High |
| 7b | Do not start a `local-only` issue | You approved the authoring half of #6 in the cloud (#31), and #32 did the same for #5. | Rewrite: authoring may be done here when the user asks; model runs may not | High |
| 7c | Respect "Blocked by" | True and cheap. | Keep | High |
| 8 | Issue 7 is mixed: edit the skill text | Done in #27. Only the laptop run is left. | Remove | High |
| 12a | Branch `issue-<number>`, body `Closes #<number>` | 10 of 19 PRs used such a branch. 8 name no issue at all, and #27, #31, #32 and #34 rightly used `Refs`, because `Closes` closes an issue with unmet criteria. Cloud sessions are also assigned a `claude/*` branch. | Rewrite: `Closes` only when every criterion is met, else `Refs`; use the branch the session gives you | High |
| 12b | Do not merge or push to `main` | Safety rule. Repeated in the PR template. | Keep | High |
| 13 | Do not touch Pi `models.json` or `.bak-*` | True, and `checks.yml` guards it. No `.bak` file is tracked, so that half is only a precaution. | Keep | High |
| 14 | No crediting lines in skills | Guarded in CI. `pr/SKILL.md:4-9` still holds a `credits:` block and `pr/CREDITS.md` exists, both older than the guard, so an agent sees a counter-example. | Keep; you decide whether the old credit stays as an exception | High |
| 15 | A skill edit is done when its issue's criteria are met; paste output | Repeated by the PR template. | Merge into 12 | Medium |
| 19 | The hook runs `uv sync`; use `uv`, not `pip` | True. | Keep | High |
| 20 | `validate`, `coverage`, `report`, `summary` work here | True, all run. Leaves out `list`, `summary --gate` and `pytest test_simulated.py`, which CI also runs. | Rewrite: list what CI runs | High |
| 21 | `run` and `regrade` do not work here, for want of codex and the login | Right for `run`. Wrong reason for `regrade`: it needs the saved run folders. Here it prints "skipped" for every file and exits 0. On the laptop it overwrites files in `evals/results/`, against line 22. | Rewrite the reason | High |
| 22 | `evals/results/` is read-only evidence | True. CI fails on a changed or deleted result. | Keep | High |

## agent-config-pr-review and README

The project skill is accurate on the whole: its commands and job names match `checks.yml`. Recommendation: keep, with small edits.

- Line 29 calls any cloud PR for a `local-only` issue wrong. Same exception as line 7 above.
- Line 48 names only `validate`. The CI job now also runs the pytest file and the gate.
- Section 3 repeats the first four checks of the CI `guards` job. That is deliberate, for PRs with no check runs.

README: `home/.agents/skills` is a tracked symlink that nothing uses; both setup scripts link `home/.claude/skills` directly. The `checks.yml` note leaves out the pytest and gate steps. In `home/.codex/config.toml` a line was inserted into the middle of the first comment. The shared Pi settings default to `gpt-5.6-luna`, while the WSL Codex config, `task-orchestrator` and the evals use `gpt-6-luna`; check whether that is meant.

Archived and study skills: nothing loads them. The setup scripts link only `skills/`; the dashboard lists them. One live reference is left (`domain.md:11`, below). Keep both folders.

## Coupling map

Made by `coupling.py` over every `.md`, `.yaml`, `.sh` and `.py` file of the 27 skills and the project skill. Matches: `/name`, `$name`, backticked name, "name skill", and bare names that are not ordinary words. The class was then set by reading each line. One match was dropped as false: `pr` in a GitLab command example.

| From | To | Where | Class |
|---|---|---|---|
| implement | code-review | SKILL:21, 23 | Required |
| implement | tdd | SKILL:18 | Required "where practical" |
| retro | writing-for-agents | SKILL:11, 44 | Required |
| research | report | SKILL:13 | Required if a decision is needed; blocked in Claude |
| tdd | codebase-design | SKILL:26 | Optional |
| implement, code-review, to-spec, to-tickets | setup-matt-pocock-skills | :13; :13, 19; :9; :11, 67 | Fallback: tell the user to run it |
| correct | setup-matt-pocock-skills | SKILL:15, 21 | Mention: same files, and overrides its "ask first" |
| setup-matt-pocock-skills | domain-modeling | domain.md:11, 45 | Optional |
| setup-matt-pocock-skills | grill-with-docs, improve-codebase-architecture | domain.md:11 | **Dangling: both archived** |
| setup-matt-pocock-skills | to-tickets, to-spec | SKILL:40 | Mention |
| tdd | code-review | SKILL:55 | Mention |
| to-tickets | implement, task-orchestrator | SKILL:63 | Mention |
| task-orchestrator | caveman, ponytail | SKILL:56 | Mention: workers do not use them |
| ponytail | caveman | SKILL:105 | Mention |
| agent-config-pr-review | caveman, ponytail | SKILL:65 | Mention |

- **Hub.** `setup-matt-pocock-skills`, with five skills pointing in. The stronger link is through files it writes: `docs/agents/check.md` is read by `implement`, `code-review`, `correct` and `task-orchestrator`, and `docs/agents/issue-tracker.md` by `code-review`, `to-spec` and `to-tickets`. `task-orchestrator` alone has no fallback when `check.md` is missing. No skill reads `docs/agents/domain.md`; it is reached only through the block setup adds to `CLAUDE.md`.
- **Cycles.** Two, both harmless: `setup` with `to-spec` and with `to-tickets`. In each, one side only mentions the other. The required edges have no cycle.
- **Dangling.** The two archived names in `domain.md:11`. Setup copies that file into other repos, so the dead names spread. In addition, `to-spec` and `to-tickets` apply a `ready-for-agent` label that no installed skill explains.
- **No skill refers to these 14:** agent-setup-review, blast-radius, correct, diagnosing-bugs, draft-only-messages, grilling, handoff, pr, prototype, read-only-audit, research, retro, sync-machines, wizard. That is no reason to remove them. Seven of them (agent-setup-review, blast-radius, correct, handoff, read-only-audit, retro, sync-machines) are manual-only in Claude, so there they run only when you remember the name.

**Longest load chain, starting from `implement`:**

| Loaded | Words |
|---|---|
| `implement` + `code-review` (required) | 1,489 |
| plus `tdd` | 2,307 |
| plus `codebase-design` | 3,285 |
| plus the reference files of both | 4,587 |
| plus `ponytail` and `caveman` from the base file | 5,822 |

## Always-loaded cost

| | Words |
|---|---|
| CLAUDE.md | 100 |
| .claude/CLAUDE.md (this repo only) | 317 |
| Skill descriptions in Claude, 14 skills | 443 |
| Skill descriptions in Codex, 21 skills | 700 |
| All 27 descriptions | 857 |

C7 therefore costs Codex 257 extra words in every session. The base text itself is small. Working inside this repo on a laptop, Claude gets the 100 words twice, as the global and the project file.

Descriptions that compete for one message:

| Message | Competing | Note |
|---|---|---|
| "Review this branch" | code-review, ponytail ("reviewing"), and in Codex blast-radius ("reviewing a small diff") | Claude Code also bundles a skill named `code-review`. Which one wins when both exist was not checked. |
| "Add this feature test-first" | tdd, ponytail | Meant to stack |
| "Design this interface" | codebase-design, ponytail ("designing code"), prototype | ponytail claims every coding verb |
| "Commit and open a PR" | pr; `implement` does it without naming `pr` | `implement` never points to `pr`, so its PRs miss the template |
| "Write this up so I can decide" | research; in Codex also report | |
| "Be brief" | caveman | Already on through the base file, so the trigger is nearly redundant |

The `trig` eval runs on Codex, so it measures the 21-skill list and says nothing about triggering in Claude.

## What check-skills.py catches

It checks frontmatter (delimiters, name, description, unquoted ": ") and backticked references to seven removed skills. Run against sample strings, it misses:

- **The slash form.** `` `/grill-with-docs` `` does not match, because the pattern wants the backtick directly before the name.
- **Every file but SKILL.md.** The real dangling reference is in `domain.md`, so it fails on both counts.
- **Seven of the names in the archive and study folders.** The list is typed by hand and lacks `ask-matt`, `codebase-inspector`, `loop-me`, `writing-fragments`, `writing-shape`, `learning-mode` and `socratic-tutor`.
- **Invocation mismatches:** the two manual-only switches disagreeing, or a skill calling one the model may not open.

Reading the folder names instead of a typed list, scanning all `.md` files, and comparing the two switches would catch C7, C12 and the dangling names in C8.

## Not checked

Whether Codex really triggers one of the seven skills on its own; whether the ponytail plugin is active on WSL; how the links look on the real machines; what Claude Code does with two skills named `code-review`.
