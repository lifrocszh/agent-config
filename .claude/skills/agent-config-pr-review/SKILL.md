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
git fetch -q origin <base> && git fetch -q origin +pull/<N>/head:pr-<N>
git worktree add ../pr-<N> pr-<N>        # check out there, not in the working tree
```

Find the issue from `Closes #<n>` in the body, then `gh api repos/lifrocszh/agent-config/issues/<n> --jq '{labels:[.labels[].name],body}'`. No `Closes` line is a finding, unless the body says there is no issue to close; then review against the purpose the body states.

CI already runs on every PR (`.github/workflows/checks.yml`: `skills`, `evals-validate`, `dashboard-tests`, `guards`, `stale-eval-warning`). Read it first and do not repeat what it proved:
`gh api repos/lifrocszh/agent-config/commits/<head-sha>/check-runs --jq '.check_runs[]|"\(.id) \(.name) \(.status) \(.conclusion)"'`
A red check is a Must fix. A green job may have skipped its real step (`evals-validate` and `dashboard-tests` do when their folder is unchanged): confirm it ran with `gh api repos/lifrocszh/agent-config/actions/jobs/<check-run-id> --jq '.steps[]|"\(.name) \(.conclusion)"'`. A PR with no check runs (merge conflict, opened before the workflow, or a stale head) gets the checks in section 3 and 4 run by hand. A green `guards` job only advises until the repo requires it, and a PR can edit `checks.yml` itself, so read any diff to `.github/` as code, not as config.

## 2. Scope and order

- Mergeable: `gh api repos/lifrocszh/agent-config/pulls/<N> --jq '"\(.mergeable) \(.mergeable_state)"'` (`null` means ask again). List the files of every other open PR; for one that shares a file, fetch it as above and run `git merge-tree --write-tree --name-only pr-<N> pr-<M>`. A `CONFLICT` line is a conflict (exit 1 alone can also mean a ref was not fetched): name the files and say which should merge first.
- Label `local-only` on the issue: a cloud PR for it is wrong; say so.
- Compare the changed files with the issue's "What to build". Anything beyond it is scope creep; name the files.
- Base is not `main`: the PR is stacked. Read the issue's "Blocked by", confirm the base PR exists and is the blocker, and state the merge order. A stacked PR whose body does not say so is a finding. After the base squash-merges, a stacked PR must be retargeted to `main` before it is merged (the head branch is not deleted automatically unless the repo setting is on).
- `.github/` changed (workflows, templates): look for untrusted text (PR body, issue body, titles, branch names) interpolated into a `run:` step instead of passed through `env:`, for `pull_request_target`, for permissions wider than the job needs, and for a label or trigger that lets an outside user queue work for agents. Then, for each job, walk what happens for the owner, an outsider, a fork PR (read-only token) and an `edited` event (title, body or base), and check that nothing sensitive reaches the public log.
- A script or workflow step changed: run it on bad input (unknown name, empty input), not only the happy path. It must fail loudly or do nothing, never pass wrongly.

## 3. Hard rules (any hit is Must fix)

Run in the worktree, against the diff from the base. Always pass `--no-renames`, because a renamed protected file otherwise lists only its new path: `git diff --name-only --no-renames origin/<base>...HEAD`.

- Touches `home/.pi/agent/models.json` or any `.bak-*`. They belong to the laptop.
- Modifies or deletes a file under `evals/results/` (`git diff --name-only --no-renames --diff-filter=MD origin/<base>...HEAD -- evals/results/`; it must print nothing). It is read-only evidence; new result files from a laptop run are fine.
- Looks like a credential in added lines: `git diff --name-only --no-renames --diff-filter=d origin/<base>...HEAD | while IFS= read -r f; do git diff --no-renames origin/<base>...HEAD -- "$f" | grep -qiE '^\+.*(api[_-]?key|secret|token|password|BEGIN [A-Z ]*PRIVATE|sk-[A-Za-z0-9_-]{20,}|github_pat_|ghp_)' && echo "$f"; done`. It prints file names only, never values. Inspect each named file without printing the matched value, and expect false positives (this skill matches its own pattern). In the draft, name the file only.
- Adds a crediting line to a skill (author, "inspired by", "based on", a `credits:` block) in added lines under `home/.claude/skills/` or `.claude/skills/`.
- Uses `pip` where `uv` is meant (`grep -n 'pip install'` in added lines).

## 4. Mechanical checks (run those the diff calls for; paste real output)

- Any `SKILL.md` changed or moved: `python3 scripts/check-skills.py` must print `ok: N skills checked`. It covers frontmatter (delimiters, `name` equals folder, `description`, unquoted `: `) and backticked references to removed skills. For a moved or archived skill, also grep for its own name in backticks across `home/.claude/skills`.
- `evals/` changed (fixture, scenario, grader or harness): `cd evals && uv sync && .venv/bin/python harness.py validate` must exit 0 with every oracle (null, gold, bad) passing.
- `dashboard/` changed: `uv run --no-project --with pytest python -m pytest dashboard/tests`.
- A skill changed: `cd evals && .venv/bin/python harness.py coverage` shows whether it now reads STALE (judged against the skill's newest result). Stale results are expected after an edit; the `needs-laptop-run` workflow labels the PR when the skill has an eval (not on a fork PR). If the label is missing, check that the workflow ran. They are re-run on the laptop; list the exact `harness.py run <scenario> --reps N` command for the user, never run it (and never `regrade`).
- New folder, skill or script: README or `.claude/CLAUDE.md` still describes the repo correctly.

Remove the worktree when done: `git worktree remove --force ../pr-<N>`.

## 5. The PR body

- Follows `.github/pull_request_template.md`: `Closes #<n>` (or a statement that there is no issue), a Stacked on line naming the base (or `none`), pasted check output, and the Rules checklist.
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
