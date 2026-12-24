---
name: correct
description: "Find the mistakes agents keep repeating in this repo and make each one impossible. Try architecture first, then types, then a lint whose error names the fix, then a test, and write docs last. Prove each check fails on a real past mistake. Repeat this each time the operator corrects you. Use for /correct."
disable-model-invocation: true
---

# Correct

The operator keeps correcting agents in this repo for the same mistakes. Change the repo so the next agent can't make them.

Assume every contributor is an agent that sees only the files it opened, copies the nearest example, and takes the shortest path that compiles. Design the repo so a change that looks right from one file is right for the whole repo.

## Step zero: bootstrap the check command

A new check needs a place to run. Before looking for mistakes, make sure the repo has all three of these, and build whichever is missing. When the operator invokes this skill, that is their yes to adding a wrapper script, a hook file and a CI job, so do not ask again as `/setup-matt-pocock-skills` does. It does not cover replacing an existing check command, hook or CI job, installing new tools, or turning the hook on in the operator's clone. Ask before any of those. If the operator already declined one of the three, leave it out and report the gap:

1. **One check command.** Read it from `docs/agents/check.md`. If that file is missing or says "none yet", use the single command the repo already has. If it has only separate commands, or none, write one wrapper (for example `./check`) that runs them in order and stops at the first failure. The command runs format, lint, types and tests together, works offline, finishes fast, and exits non-zero on any failure. If the repo has no formatter, linter, type checker or tests, wire in the ones it has and report the gap. If an existing check needs the network or is slow, leave it in its current CI job and report that too.
2. **A hook that runs it.** Commit a pre-commit or pre-push hook that calls that command, and record how to enable it in the notes of `docs/agents/check.md`.
3. **A CI job that runs it.** Call the same command, not a copy of its steps.

Run the command on the current HEAD. If it fails, do not drop the failing step, loosen its config, or reformat the whole repo to get a pass. Fix small failures in their own commit. For larger ones, stop and show the operator the failures before going on. Then record the exact command in `docs/agents/check.md` and in the `### Check command` entry of the `## Agent skills` block, the same places `/setup-matt-pocock-skills` uses. Edit whichever of `CLAUDE.md` or `AGENTS.md` exists, `CLAUDE.md` first. If neither exists, ask which to create. Every check you add below runs from this command.

## Find the mistake classes

Then read recent commits, reverts, review comments, agent instruction files, and comments that explain workarounds. Group the mistakes into classes. A class counts once it has happened twice.

## Fix each class at the highest level that works

1. **Eliminate it with architecture.** Give each piece of state one owner and each task one supported way. Hide internals so the wrong import fails. Replace hand-synced lists with one source of truth. Delete old ways and dead code an agent would copy.
2. **Enforce it with types so the bad state can't be written.** If bad code still compiles, add a lint or CI check whose error names the file, type, or function to use instead. If the pattern is already common, fail only when a change adds more.
3. **Test the behavior.** Fix or delete any test that still passes when the behavior it checks breaks, or that fails when only the internals change.
4. **Write docs or agent rules last, only for judgment calls.** Nothing fails when an agent skips them.

## Fix and prove

Then fix the most frequent classes now, one commit each. Prove each new check fails on a real past mistake.

A check that only knows the past mistakes misses the next one. After it catches them, write two near variants of the class: the same mistake, spelled differently and in a different file. Keep the check only if it catches both variants and still passes the repo's current HEAD. If it misses one, widen it to match the class rather than the example, or move the fix to a higher level, and test again with two new variants. Remove the variants when you are done.

Run the same command locally and in CI. Exceptions go on the offending line with a reason, an expiry date, and a human's approval.

## Keep the rule table

Last, keep a table in the agent instruction file that pairs each rule with what enforces it. When the operator corrects you, fix the mistake and add the rule. If the rule was already there and nothing enforces it, that's a repeat, so fix it at the highest level in the same change. Drop a rule once its mistake can't happen.

**Reply:** the check command and what you built for it, then each class with its evidence, the level you picked, why a higher level didn't work, and the two near variants its check caught.
