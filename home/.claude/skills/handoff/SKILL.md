---
name: handoff
description: Compact the current conversation into a handoff or checkpoint for another agent or a later session to pick up. Use before switching chats, compacting context, or leaving a long job running; use again on return to verify what changed.
argument-hint: "What will the next session be used for?"
disable-model-invocation: true
---

Write a handoff so a fresh agent can continue the work without the user pasting history.

## Capture, with evidence

1. **Goal**: the goal, the acceptance test, decisions made, and what is out of scope.
2. **State**: for each repo or worktree, the exact branch, commit and uncommitted edits (`git status`, `git rev-parse HEAD`). A branch name alone can point to different code tomorrow.
3. **Jobs**: for anything running, the run ID, latest output time, completed units and log path. An old process ID alone is not proof of progress; check it is still alive and producing output.
4. **Next**: the first safe check for the next session, the next decision, and any approvals still needed.
5. **Skills**: a "suggested skills" section naming which skills the next agent should load.

Do not duplicate content already captured in other artifacts (specs, plans, ADRs, issues, commits, diffs). Reference them by path or URL. Redact secrets and personal information.

## Where it goes

Print the whole handoff in the reply so the user can paste it, and also save it to `~/.agent-handoffs/<date>-<topic>.md` (create the folder). Say the path. The other machine cannot read that folder unless it is synced, so on cross-machine work rely on the pasted text.

## On return

If the user passes an existing handoff, re-check every item under State and Jobs against reality first, and list anything that changed before doing new work.

This skill does not snapshot Git, rewind edits or start a new thread.

If the user passed arguments, treat them as a description of what the next session will focus on and tailor the doc accordingly.
