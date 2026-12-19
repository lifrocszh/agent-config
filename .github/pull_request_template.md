Closes #<!-- issue number goes here -->

## Stacked on

PR number and branch, or `none`. If stacked, say so here and name the base.

## Changes

- 

## Check output

Paste the exact output of every command the issue's acceptance criteria name. For unmet criteria, write why instead and leave the box unchecked in the issue.

```
<paste output here>
```

## Skill or eval changes

- [ ] No skill changed, or its eval results are stale and the PR has the needs-laptop-run label
- [ ] After any change under evals/, `cd evals && .venv/bin/python harness.py validate` passes every oracle

## Rules

- [ ] Did not touch home/.pi/agent/models.json or any .bak file
- [ ] No credentials in the diff
- [ ] No crediting lines added to skills
- [ ] Not merged by the agent; not pushed to main
