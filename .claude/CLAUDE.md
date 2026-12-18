# Working on agent-config from a cloud session

This repo is the user's agent setup. `home/` mirrors their home directory, and `setup-links.sh` symlinks it on a laptop. Skills live in `home/.claude/skills/<name>/SKILL.md`. Nothing in a cloud session links `home/` anywhere, so edit the files in place.

## What to work on

Work from the GitHub issues. Issue 1 is the parent epic with the pilot results. The label `cloud-ok` marks issues you can finish in a cloud session. The label `local-only` marks issues that need the user's laptop (model logins, other repos, symlinks). Do not start a `local-only` issue; say why it is blocked and move on. Respect each issue's "Blocked by" line.
Issue 7 is mixed: edit the skill text, leave its `harness.py run` acceptance box unchecked, and say so in the pull request.

## How to work

- Branch per issue, named `issue-<number>`. Open a pull request whose body says `Closes #<number>`. Do not merge it and do not push to `main`.
- Do not touch `home/.pi/agent/models.json` or its `.bak-*` files. They belong to the laptop.
- Do not add crediting lines to skills.
- A skill edit is done when its issue's acceptance criteria are met. Run any grep or command the issue gives, and paste the output in the pull request.

## Evals harness (`evals/`)

- Setup is automatic: the session hook runs `uv sync` in `evals/`. Use `uv`, not `pip`.
- Works here: `cd evals && .venv/bin/python harness.py validate`, `coverage`, `report`, `summary`. After any change to a fixture, scenario or grader, `validate` must still pass every oracle (null, gold, bad).
- Does not work here: `harness.py run` and `regrade`. They need the codex CLI and the user's model login, which only exist on their laptop. Do not try to fake or work around that, and never put credentials in the repo.
- `evals/results/` is the saved pilot data. Treat it as read-only evidence.
