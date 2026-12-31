# agent-config

Personal, cross-workstation configuration source for Codex, Pi, shared skills, tmux, and a CLI inventory.

## Contents

- `CLAUDE.md` is the shared base instruction file, linked as `~/.claude/CLAUDE.md` and as `AGENTS.md` for Codex and Pi.
- `home/.claude/skills/` contains the skills and their supporting files, linked as both `~/.claude/skills` and `~/.agents/skills`. Its `synced/` folder is written by the Claude desktop app and is git-ignored.
- `home/.pi/agent/` contains Pi's settings profiles and model catalog.
- `home/.codex/config.toml` records portable Codex defaults. `config.wsl.toml` records this WSL host's complete Codex config, including local project paths and MCP command.
- `home/.tmux.conf` is the shared tmux config. Clipboard command switches between `pbcopy` on macOS and `clip.exe` when `WSL_DISTRO_NAME` is set.
- `dashboard/` is a local skills monitor: `python3 dashboard/server.py` (see its README).
- `tools.toml` is a human-maintained inventory only. It installs, upgrades, and removes nothing. WSL entries await inventory.

## Link the shared files

Clone the repository, then run the link setup. It creates the shared links and moves any existing target aside into a dated `$HOME/.agent-config-backup-*` directory. It does not install packages or edit Codex/Pi settings.

```sh
git clone https://github.com/lifrocszh/agent-config.git "$HOME/projects/agent-config"
cd "$HOME/projects/agent-config"
./setup-links.sh
```

`CLAUDE.md` is linked into Claude, Codex and Pi. The skills folder is shared across Claude and other compatible agents through `~/.agents/skills`. Pi's custom model catalog and tmux config are linked directly. On WSL, Codex and Pi settings also link to their WSL profiles. Existing files are backed up first.

On macOS and other hosts, merge `home/.codex/config.toml` and `home/.pi/agent/settings.shared.json` into local settings after reviewing host-specific entries. The shared Pi settings pin the four managed extension packages; run `pi update --extensions` after syncing settings to install or update them. WSL settings are fully repo-backed and declare the same packages. `setup-links.sh` also links the OpenAI service-tier extension config. `home/.pi/agent/models.json` defines the SoCLaaS provider and reads its key from `SOCLAAS_API_KEY`; create `~/.config/soclaas/soclaas.env` on each machine. Do not copy authentication files or machine identity values into this repository.

After `git pull`, linked files update in place. Start a new Codex session, run `/reload` in Pi, and reload tmux with its configured `prefix+r` binding. `tools.toml` remains informational; install or update CLI tools manually for each operating system.

## Local machine inventory

The Mac inventory reflects current top-level Homebrew formulae. `rg` currently resolves to the Codex CLI bundled binary. Add WSL tools and package-manager details after checking that environment. The inventory is a reference only; install or update tools manually.

## Windows without WSL

`setup-links.ps1` is the native Windows counterpart of `setup-links.sh`: it junctions the skills folder into `~/.claude/skills` and `~/.agents/skills` and copies `CLAUDE.md` to `~/.claude/CLAUDE.md` and `~/.codex/AGENTS.md`. Rerun it after a `git pull` that changes `CLAUDE.md`. `setup-links.ps1 -Check` reports links that are missing or stale.

## Notes

- `x-test-2` is the SoCLaaS alias for the cheap worker route used by `task-orchestrator`. Keep it.
- `home/.claude/skills-archive/` holds retired skills (kept in git, not loaded). `home/.claude/skills-study/` holds study-only skills; link them into `skills/` when wanted.
- `home/.claude/skills/rex/` is a stub the Rex CLI writes on the laptop. It is git-ignored, not committed, so it never shows as untracked.
- `.github/` holds the PR checks (`checks.yml`: skill lint and dangling references, the eval checks when `evals/`, a skill or `scripts/` changes, dashboard tests, guards, a stale-eval warning), `labels.yml` (copies `cloud-ok`/`local-only` onto issues and PRs, marks stacked PRs), an issue form and a PR template. `scripts/check-skills.py` is the skill lint and runs locally too: `python3 scripts/check-skills.py`.
- `agent-setup-review` is the periodic review skill: scan, report, user verdicts, then prune chats older than 2 months. Run it by hand.
