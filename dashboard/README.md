# Skills monitor

A local dashboard to browse, edit and understand the skills and the shared base prompt in this repo. Standard library only (Python 3.11+), no install step.

```sh
python3 dashboard/server.py
```

It listens on `127.0.0.1:8765` only, so it is reachable from this machine and nowhere else, and opens the page in Brave (`open -a "Brave Browser"` on macOS). Use `--no-open` to skip the browser, `--port N` to change the port, `--root PATH` to point at another checkout. Ctrl-C stops it.

Tests: `uv run --no-project --with pytest python -m pytest dashboard/tests`

## What it shows

- **Skills**: active skills from `home/.claude/skills/`, plus the desktop-managed `synced/` skills. Archived and study skills are filters. Each row has name, source, description, Git status and the latest eval status. Search, sort and source filters sit at the top.
- **Skill page**: Edit, rendered Preview, Review & save (diff against disk), Code blocks, References, Map (focused graph), Files (read-only preview of linked scripts and supporting files), History (working-tree diff and recent commits from this repo).
- **Base prompt**: `CLAUDE.md`, with the same editor. `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` and `~/.pi/agent/AGENTS.md` are shown as aliases of that one file, with their state on this machine. No separate Pi prompt is assumed.
- **Map**: every explicit skill-to-skill reference as a graph, filtered by source, with a code-block count per skill. The focused graph on a skill page adds scripts, files and unresolved references.
- **Evals**: the latest matched result per skill, stale flags, and results that could not be matched.

## Saving

- Saves go straight into the existing file, in place, so symlinks and the inode are kept. There is no separate history and nothing is committed; use Git as usual.
- Before saving you see a diff against what is on disk. If the file changed on disk after you opened it, the save is refused until you tick an explicit overwrite box. Your unsaved edits survive refreshes and rescans.
- Frontmatter is checked (`name`, `description`, name equals folder, quoting). Errors are shown, and you can still save after an explicit confirmation.
- `synced/` skills are labelled desktop-managed: the Claude desktop app may overwrite them, and they have no Git history while they stay ignored.
- Only discovered `SKILL.md` files and `CLAUDE.md` can be saved. Requests with a foreign `Host` or `Origin` header are refused.

## How references and evals are read

- A reference is explicit: a backticked skill name or `/name`, a `Skill tool with "name"` phrase, a markdown link, or a backticked path that exists in the skill folder or starts with `./`, `../`, `scripts/`, `references/`, `agents/` or `assets/`. Bare names such as `CONTEXT.md` belong to the target repo and are ignored. A listed reference that does not exist is shown as unresolved.
- Evals are read from `evals/results/**/*.json` using `scenario`, `arm`, `stamp`, `model`, `skills` and `skill_hashes`. A result matches a skill when it lists the skill and stores its hash. The latest match is shown; it is `stale` when the stored hash differs from the skill folder's hash now (same algorithm as `evals/harness.py`). Results that are unreadable, or name a skill that no longer exists, are listed as unmatched. Baseline arms list no skills and are controls, not matches.

## Not built yet

Invocation counts, launching evals, manual dependency corrections, creating and deleting skills.
