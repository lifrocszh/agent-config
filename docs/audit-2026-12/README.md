# Audit of the skills and base instructions, December 2026

Written on 31 December 2026 against commit 2b31a69. **No skill or instruction file was changed.** The harness fixes from the same audit are in a separate pull request.

- `skills.md`: every skill, with the reason, the confidence, what would be lost and the smallest change.
- `base-instructions.md`: every rule in `CLAUDE.md` and `.claude/CLAUDE.md`, and the map of which skill calls which.
- `scenarios.md`: draft evals for the 12 skills that have none, ranked. Working prototypes of the first three are in `drafts/`.

## In short

Keep 14 skills, rewrite 13, merge none, remove none. Most rewrites are cuts or small repairs. The bigger problem is not overlap but links between skills that do not work: a review that sees no changes, a scope check that goes blank, a call to a skill the agent may not open.

There is no evidence yet to justify removing a skill. 20 of the 27 have no saved eval result, and most of the pilot tasks were so easy that skills could not show a gain. The four closest to removal, and what would settle each:

| Skill | What would settle it |
|---|---|
| `codebase-design` | Its main caller is archived. If you never type or trigger it, archive it too. |
| `diagnosing-bugs` | No gain at 1.6 to 2.2 times the wall time. If `h2` shows none either, archive it. |
| `blast-radius` | No gain on a saturated task. If `h3` shows none, archive it. |
| `draft-only-messages` | Overlaps `CLAUDE.md` line 5. Two extra clauses there could replace it. |

## Fix first, whatever you decide about the rest

1. **`prune_old.py` can delete chats you meant to keep.** `--days=365 --apply` silently uses 60 days, and the deletion is permanent. Until it is fixed, write `--days 365` with a space. The script also never lists the exact targets, which your own base rule requires.
2. **Seven hand-only skills can be started by Codex itself** (C7). One three-line file each fixes it. One of the seven is the skill that runs the script above.
3. **`implement` reviews an empty diff** (C1) and its scope check goes blank after a commit (C2).
4. **`task-orchestrator` can tell an agent to revert other people's edits.** It checks file ownership as if each worker had its own worktree, but never creates one.

## Recommendation for each skill

| Skill | Do | Confidence | Main reason |
|---|---|---|---|
| `implement` | rewrite, small | high | Its review and scope steps do not work as written |
| `tdd` | keep, two lines | high | Clear effect: tests ran first in 3 of 3 runs against 0 of 3. Needs a rule for when no user is there |
| `code-review` | rewrite, small | high | The only skill with a better outcome on both models. Cannot see uncommitted work |
| `ponytail` | rewrite, to about 40% | medium | Good core, says it three times. Some of its "less code" is fewer tests |
| `correct` | keep, do not extend | medium | The only measured loss. The fix from #27 has not been run |
| `blast-radius` | keep, trim | medium | No gain, but the task was saturated |
| `diagnosing-bugs` | rewrite, to about half | medium | Longest of its group, no gain, slower |
| `codebase-design` | rewrite, to one file | medium | Side files serve an archived skill |
| `prototype` | rewrite, shorten side files | low | No evidence either way |
| `grilling` | keep | high | Short and specific |
| `to-spec` | keep, small fixes | high on the faults | Dead label; publishes without showing the draft |
| `to-tickets` | keep, small fixes | high | Asks for a missing seam after drafting; same dead label |
| `domain-modeling` | rewrite, light | medium | States the same rules two or three times |
| `research` | rewrite, two lines | high | Ends in a skill it cannot open |
| `setup-matt-pocock-skills` | rewrite the templates | high | Copies two dead names and a wrong GitLab flag into other repos |
| `wizard` | keep, fix `template.sh` | high | Four faults found by running or reading the template |
| `writing-for-agents` | rewrite, shorten | medium | 1,775 words, breaks its own rule on length |
| `handoff` | keep | high | Asks for what summaries leave out |
| `caveman` | keep, small edit | medium | Its scope differs from the base rule on teaching and reports in chat |
| `pr` | rewrite, mostly cuts | high on the faults | Ignores a repo's own template; contains a broken example |
| `report` | keep, let agents open it | high | Short and specific, but unreachable for `research` |
| `retro` | keep, small edit | medium | Does not read the recorded check command. Do it together with #13 |
| `read-only-audit` | keep | high | Goes well beyond the base rule |
| `draft-only-messages` | keep | medium | Adds the marked gap and the drafts folder |
| `sync-machines` | keep | medium | Check-only by default, proof after copying |
| `task-orchestrator` | rewrite | high on the faults | Ownership check needs worktrees; brief says offline for a route used for web search |
| `agent-setup-review` | rewrite, deletion first | high | See above; its counts also miss `$pr` and Pi `$name` calls |

## Base instructions

`CLAUDE.md` is 100 words and in good shape. Keep all its rules. Three need clearer wording: who is exempt from `caveman` and `ponytail`, what counts as publishing, and that Brave applies on your own machines. "Give me the exact command" is the first to go if you want it shorter.

`.claude/CLAUDE.md` is partly out of date. Remove the issue 7 paragraph. Rewrite the rules on labels, on `Closes`, and on what runs in the cloud.

## Your decisions

1. **Does an issue, a pull request or an issue comment count as "publishing"?** Suggested wording for `CLAUDE.md` line 5: "A PR or issue I asked for is fine; show me the text first when I am there."
2. **Shall I apply the four "fix first" items?** They edit skills, so they waited.
3. **Which rewrites do you want?** Suggested order: `implement`, `code-review`, `setup-matt-pocock-skills`, `task-orchestrator`, `research` with `report`, then the shortening ones. Shorten `ponytail`, `diagnosing-bugs` and `code-review` only with an eval run before and after.
4. **Should Codex show skill descriptions?** It hides them by default (C9). Turning them on costs about 5.6 KB of prompt per session and makes descriptions count.
5. **Keep the name `code-review`?** In Claude Code it replaces the built-in command of the same name, which looks for general bugs. Yours does not. Rename yours, or add a bug pass.
6. **Which draft evals should be built?** Suggested: 1 to 3, which are written. The first needs no model run. Lifting the exclusions of `writing-for-agents`, `caveman`, `pr` and `retro` is part of this choice.

## What was not checked

How often you really use each skill: the chat logs are on your machines. Behaviour of Codex with a login, of Pi, and of the links on your machines. No model was run for this audit.
