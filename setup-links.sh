#!/usr/bin/env sh
set -eu

repo_dir=$(CDPATH= cd "$(dirname "$0")" && pwd -P)
backup_dir=""

link_path() {
  source_path=$1
  target_path=$2
  backup_path=$3

  if [ ! -e "$source_path" ]; then
    printf 'Missing source: %s\n' "$source_path" >&2
    exit 1
  fi

  mkdir -p "$(dirname "$target_path")"

  if [ -L "$target_path" ] && [ "$(readlink "$target_path")" = "$source_path" ]; then
    printf 'Already linked: %s\n' "$target_path"
    return
  fi

  if [ -e "$target_path" ] || [ -L "$target_path" ]; then
    if [ -z "$backup_dir" ]; then
      backup_dir="$HOME/.agent-config-backup-$(date '+%Y-%m-%d-%H%M%S')"
    fi
    mkdir -p "$(dirname "$backup_dir/$backup_path")"
    mv "$target_path" "$backup_dir/$backup_path"
    printf 'Backed up: %s\n' "$target_path"
  fi

  ln -s "$source_path" "$target_path"
  printf 'Linked: %s\n' "$target_path"
}

# Drop links left dangling by a moved repo or removed files (e.g. Pi APPEND_SYSTEM.md).
for stale in "$HOME/.pi/agent/APPEND_SYSTEM.md" "$HOME/.pi/agent/prompts" "$HOME/.pi/agent/agents"; do
  if [ -L "$stale" ] && [ ! -e "$stale" ]; then rm "$stale"; printf 'Removed dangling: %s\n' "$stale"; fi
done

link_path "$repo_dir/CLAUDE.md" "$HOME/.codex/AGENTS.md" ".codex/AGENTS.md"
if [ -n "${WSL_DISTRO_NAME:-}" ]; then
  link_path "$repo_dir/home/.codex/config.wsl.toml" "$HOME/.codex/config.toml" ".codex/config.toml"
fi
link_path "$repo_dir/CLAUDE.md" "$HOME/.pi/agent/AGENTS.md" ".pi/agent/AGENTS.md"
link_path "$repo_dir/CLAUDE.md" "$HOME/.claude/CLAUDE.md" ".claude/CLAUDE.md"
link_path "$repo_dir/home/.claude/skills" "$HOME/.claude/skills" ".claude/skills"
link_path "$repo_dir/home/.claude/skills" "$HOME/.agents/skills" ".agents/skills"
link_path "$repo_dir/home/.pi/agent/extensions/pi-openai-service-tier.json" "$HOME/.pi/agent/extensions/pi-openai-service-tier.json" ".pi/agent/extensions/pi-openai-service-tier.json"
if [ -n "${WSL_DISTRO_NAME:-}" ]; then
  link_path "$repo_dir/home/.pi/agent/settings.wsl.json" "$HOME/.pi/agent/settings.json" ".pi/agent/settings.json"
fi
link_path "$repo_dir/home/.pi/agent/models.json" "$HOME/.pi/agent/models.json" ".pi/agent/models.json"
link_path "$repo_dir/home/.tmux.conf" "$HOME/.tmux.conf" ".tmux.conf"

printf 'Shared links ready. Merge Codex/Pi settings templates on non-WSL hosts; no packages were installed.\n'
