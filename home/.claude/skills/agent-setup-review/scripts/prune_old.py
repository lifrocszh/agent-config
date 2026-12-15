#!/usr/bin/env python3
"""Delete agent chat history older than N days (default 60) for Claude Code, Codex and pi.

Dry run by default: lists what WOULD be deleted. Pass --apply to delete, permanently.
Only touches session logs. Never touches config, memory, skills, plugins, settings or history.jsonl.
usage: prune_old.py [--days 60] [--home HOME] [--apply]
"""
import os, sys, glob, time, json, shutil

days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 60
home = sys.argv[sys.argv.index("--home") + 1] if "--home" in sys.argv else os.path.expanduser("~")
apply = "--apply" in sys.argv
cutoff = time.time() - days * 86400

def newest(path):
    """Latest modification time of a file, or of anything inside a folder."""
    if os.path.isfile(path):
        return os.path.getmtime(path)
    best = os.path.getmtime(path)
    for root, _, files in os.walk(path):
        for f in files:
            best = max(best, os.path.getmtime(os.path.join(root, f)))
    return best

targets = []  # (tool, path)
# Claude Code: <projects>/<project>/<session>.jsonl plus an optional sibling folder <session>/ (tool-results, subagents)
for p in glob.glob(os.path.join(home, ".claude", "projects", "*", "*.jsonl")):
    stem = p[:-6]
    unit = [p] + ([stem] if os.path.isdir(stem) else [])
    if max(newest(u) for u in unit) < cutoff:
        targets.extend(("claude", u) for u in unit)
# Codex: rollout files (.jsonl or .jsonl.zst) in sessions and archived_sessions
for d in ("sessions", "archived_sessions"):
    for p in glob.glob(os.path.join(home, ".codex", d, "**", "rollout-*"), recursive=True):
        if os.path.isfile(p) and os.path.getmtime(p) < cutoff:
            targets.append(("codex", p))
# pi
for p in glob.glob(os.path.join(home, ".pi", "agent", "sessions", "**", "*.jsonl"), recursive=True):
    if os.path.getmtime(p) < cutoff:
        targets.append(("pi", p))

summary = {}
for tool, p in targets:
    size = os.path.getsize(p) if os.path.isfile(p) else sum(
        os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(p) for f in fs)
    s = summary.setdefault(tool, {"items": 0, "mb": 0.0})
    s["items"] += 1; s["mb"] += size / 1e6

if apply:
    for tool, p in targets:
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError as e:
            print("failed:", p, e, file=sys.stderr)
for s in summary.values(): s["mb"] = round(s["mb"], 1)
print(json.dumps({"mode": "DELETED" if apply else "dry-run", "older_than_days": days,
                  "cutoff": time.strftime("%Y-%m-%d", time.localtime(cutoff)), "summary": summary}, indent=1))
