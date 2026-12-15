---
name: agent-setup-review
description: Periodic review of the user's agent setup. Scans chat histories on every machine, reports what to keep, improve or remove among skills and base prompts, waits for the user's verdicts, applies them, then deletes chat threads older than 2 months. Run only when the user types it.
argument-hint: "Optional: machines or tools to include"
disable-model-invocation: true
---

A human-triggered, four-stage review: **scan, suggest and report, user verdicts, apply and prune**. Never skip a stage or reorder them. Chat content is private: paraphrase, never quote beyond about 8 words, no personal details in any report.

## 1. Scan (read-only)

1. List the machines: this one plus every saved SSH connection (`list_start_targets`). Ask nothing else unless a machine is unreachable.
2. On each machine run `scripts/digest.py <outdir>` from this skill's folder. It reads Claude Code, Codex (including `.zst`) and pi logs and writes per-session digests and `aggregate.json`. Use an output folder outside every agent folder (scratchpad or `/tmp`). If the `zstandard` module is missing, use the `zstd` command line tool, and never install packages without the user's yes. For a remote machine start a read-only session there (Haiku is enough) with the script text in the brief.
3. Inventory: every skill (name, description, line count, whether `disable-model-invocation` is set), the base prompt files (`CLAUDE.md`, `AGENTS.md`), hooks and the rule-like parts of Codex and Claude settings. Check the links actually resolve on each machine; a skill the agent cannot see is not evidence it is unwanted.
4. Delegate the reading of digests to cheap parallel agents, one per machine and tool, returning counts and paraphrased patterns only.

## 2. Suggest and report

Synthesise, then have the strongest available model review the draft for errors in cause and effect before you show it. Rules for the evidence:

- Count only skills the user typed (slash command or `$name` in a prompt) and skills the model chose on its own. Exclude worker sessions (`worker_like`), hook injections and subagent sessions.
- A slash-only skill with zero use means the user never typed it, not that the model failed to trigger it.
- Check that other skills do not reference a skill before suggesting its removal.
- Treat read-only, draft-only, deletion and offline rules as safety rules, never as outdated guardrails.
- State coverage gaps: history start date, unreadable files, unlinked skills, regex estimates.

Produce one HTML artifact: every skill with **keep / improve / remove** and a one-line reason; comments on the base prompts and hooks; repeated instructions worth packaging as skills; skills that do not fit an autonomous software factory; the biggest evidence caveats. If a previous review exists in `~/.agent-review/`, say what changed since. Then **stop and ask for the user's verdicts**. Edit nothing before they answer.

## 3. Apply the user's verdicts

Only what the user approved. Use `git mv` into `home/.claude/skills-archive/` rather than deleting a skill. Commit locally; push only if the user says so. Reload links on every machine and say which machine still needs a `git pull`.

## 4. Archive, then prune

1. Save `aggregate.json` and the report (no prompts, no chat text) to `~/.agent-review/<date>/` so the next review can compare.
2. Run `scripts/prune_old.py --days 60` on every machine. It is a dry run by default and lists counts and sizes per tool.
3. Show the user the counts per machine and tool and say it is permanent and cannot be undone. Wait for an explicit yes.
4. Run again with `--apply` on each machine. Also remove Claude desktop sessions older than 2 months (list with `list_sessions`, delete with `delete_session`), never the current session and never a running one.
5. Report what was deleted. Do not touch config, memory, skills, plugins or `history.jsonl`.
