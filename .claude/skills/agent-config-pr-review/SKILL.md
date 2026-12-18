---
name: agent-config-pr-review
description: "Review a pull request in lifrocszh/agent-config against its issue and this repo's rules, and draft the verdict for the user. Use when asked to review, check or triage an open PR in this repo. Draft only: never posts, approves or merges."
disable-model-invocation: true
---

# Review a PR in agent-config

Read-only. Produce a draft review for the user to read and send. Do not comment on the PR, approve, request changes, merge or push. Use `gh api` (REST only).

## 1. Gather

```
gh api repos/lifrocszh/agent-config/pulls/<N> --jq '{title,base:.base.ref,head:.head.ref,draft,body}'
gh api repos/lifrocszh/agent-config/pulls/<N>/files --paginate --jq '.[]|"\(.status) \(.filename)"'
git fetch -q origin pull/<N>/head:pr-<N>
git worktree add ../pr-<N> pr-<N>        # check out there, not in the working tree
```

Find the issue from `Closes #<n>` in the body, then `gh api repos/lifrocszh/agent-config/issues/<n> --jq '{labels:[.labels[].name],body}'`. No `Closes` line is a finding.

## 2. Scope and order

- Label `local-only` on the issue: a cloud PR for it is wrong; say so.
- Compare the changed files with the issue's "What to build". Anything beyond it is scope creep; name the files.
- Base is not `main`: the PR is stacked. Read the issue's "Blocked by", confirm the base PR exists and is the blocker, and state the merge order. A stacked PR whose body does not say so is a finding.

## 3. Hard rules (any hit is Must fix)

Run in the worktree, against the diff from the base: `git diff --name-only origin/<base>...HEAD`.

- Touches `home/.pi/agent/models.json` or any `.bak-*`. They belong to the laptop.
- Edits anything under `evals/results/`. It is read-only evidence.
- Looks like a credential in added lines: `git diff origin/<base>...HEAD | grep -nE '^\+.*(api[_-]?key|secret|token|password|BEGIN [A-Z ]*PRIVATE)'`, then read each hit.
- Adds a crediting line to a skill (author, "inspired by", "based on", a `credits:` block) in added lines under `home/.claude/skills/`.
- Uses `pip` where `uv` is meant (`grep -n 'pip install'` in added lines).

## 4. Mechanical checks (run those the diff calls for; paste real output)

- Any `SKILL.md` changed or moved: no reference to a skill that does not exist. This must print nothing:
  `grep -rnE '`(unslop|how|why|triage|wayfinder|grill-with-docs|improve-codebase-architecture)`' home/.claude/skills --include=SKILL.md`
  For a moved or archived skill, also grep for its own name in backticks across `home/.claude/skills`.
- Frontmatter of each changed `SKILL.md`: opens with `---`, has `name` equal to the folder and a `description`, and a value containing `: ` is quoted.
  `for f in $(git diff --name-only origin/<base>...HEAD | grep 'SKILL.md$'); do [ -f "$f" ] && sed -n '1,6p' "$f"; done`
- `evals/` changed (fixture, scenario, grader or harness): `cd evals && uv sync && .venv/bin/python harness.py validate` must exit 0 with every oracle (null, gold, bad) passing.
- `dashboard/` changed: `uv run --no-project --with pytest python -m pytest dashboard/tests`.
- A skill changed: `cd evals && .venv/bin/python harness.py coverage` shows whether it now reads STALE. Stale results are expected after an edit. They are re-run on the laptop; list the exact `harness.py run <scenario> --reps N` command for the user, never run it (and never `regrade`).
- New folder, skill or script: README or `.claude/CLAUDE.md` still describes the repo correctly.

Remove the worktree when done: `git worktree remove --force ../pr-<N>`.

## 5. The PR body

- Has `Closes #<n>` and, for a stacked PR, names its base.
- For every acceptance criterion in the issue: the command output is pasted, or the criterion is stated as unmet with the reason. An unmet criterion hidden behind `Closes` is a finding (merging closes the issue).
- Criteria that need the laptop (`harness.py run`, model logins) are not claimed as done.

## 6. Skill text (judgement, keep short)

- The `description` says when to use the skill, not how it works. Short.
- The change adds a mechanism (a command, a gate, a stop condition), not restated advice. The pilot (issue #1) found most skills add cost and no correctness lift, so a new rule needs a reason and, where an eval exists, a scenario it should move.
- No conflict with the base prompt `CLAUDE.md` (caveman chat, ponytail for coding, never post for the user).

## Output

Plain prose and short lists, no persona styling. Draft for the user to send:

- Verdict: ready to merge, changes needed, or blocked (by what).
- Must fix: rule breaks and unmet criteria presented as met, each with file and evidence.
- Should fix: scope creep, missing docs, weak wording.
- Checks run: each command and its result. Checks not run, and why.
- For the user to run: exact commands for anything local-only.
