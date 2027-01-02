---
name: implement
description: "Implement work from a spec or tickets, from a focused change to a multi-ticket task graph."
disable-model-invocation: true
---

Implement the requested work and deliver it in the repository's normal workflow.

## Done means

Work is done only when both hold:

1. The repo's check command is green. Read it from `docs/agents/check.md` (also named in the `## Agent skills` block of `AGENTS.md`) and run it exactly as written. If the file is missing, say so and tell the user to run `/setup-matt-pocock-skills`.
2. The diff stays inside the ticket's scope. Compare `git diff --name-only` (plus untracked files) with the ticket's "Scope" line or owned files. Revert any edit outside it, or stop and ask if the ticket needs it. Do not widen the scope yourself.

## Choose the workflow

- **Focused change or one ticket:** work on the current branch. Use `/tdd` where practical, at agreed seams; typecheck and run focused tests during implementation, then run the full suite once at the end.
- **Spec with multiple dependent tickets:** treat tickets as a task graph, not a checklist. Read the spec and tickets, identify the ready frontier, and work through it until the full spec is implemented. Give every worker its own worktree, and use implementer subagents for independent tickets when parallel work is available and useful. Keep shared context in links to the spec, tickets, and notes rather than repeating it in handoffs. Use an exploration subagent only when it would materially help multiple implementers.

For a multi-ticket spec, use one branch and draft PR when the repository's workflow supports them. Mark the PR as closing the spec and its tickets. Merge completed ticket work into that branch as blockers clear. After all tickets are done, run `/code-review` against the spec and repository standards, address findings, mark the PR ready, and clean up worktrees.

For either workflow, run `/code-review` when implementation is complete, on the whole branch with your uncommitted work, not only your last edit. Fix any findings, including those in earlier commits on the branch when the ticket or spec covers them, and commit the finished work to the appropriate branch. If no PR workflow or required tool is available, complete the work on the current branch and report the limitation.
