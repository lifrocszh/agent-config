#!/usr/bin/env python3
"""Read-only digester for Claude Code / Codex / pi session logs (used by the agent-setup-review skill).
Writes compact per-session digests (JSONL) + an aggregate stats JSON. Never modifies sources.
usage: digest.py OUTDIR [--home HOME]
"""
import json, os, re, sys, glob, collections, datetime, io
try:
    import zstandard
except Exception:
    zstandard = None
SKIPPED_ZST = 0

def open_lines(path):
    global SKIPPED_ZST
    if path.endswith(".zst"):
        if zstandard is None:
            SKIPPED_ZST += 1
            return iter(())
        fh = open(path, "rb")
        return iter(io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(fh), encoding="utf-8", errors="replace"))
    return iter(open(path, encoding="utf-8", errors="replace"))


out = sys.argv[1]
home = os.path.expanduser("~")
if "--home" in sys.argv:
    home = sys.argv[sys.argv.index("--home") + 1]
os.makedirs(out, exist_ok=True)
CAP_PROMPT = 260
CAP_PROMPTS_PER_SESSION = 40

def text_of(content):
    if isinstance(content, str):
        return content
    parts = []
    if isinstance(content, list):
        for c in content:
            if isinstance(c, dict):
                if c.get("type") in ("text", "input_text", "output_text"):
                    parts.append(c.get("text", ""))
    return "\n".join(parts)

def is_system_noise(t):
    s = t.lstrip()
    return (not s) or s.startswith(("<system-reminder", "<environment_context", "<user_instructions",
            "<local-command", "<command-message", "Caveat:", "<permissions", "<INSTRUCTIONS",
            "# AGENTS.md", "<turn_aborted", "<skills_instructions", "<collaboration_mode"))

CMD_RE = re.compile(r"<command-name>/?([^<]+)</command-name>")
DOLLAR_RE = re.compile(r"(?<![\w$])\$([a-z][a-z0-9-]{2,40})\b")
SKILLREAD_RE = re.compile(r"skills[/\\]([A-Za-z0-9_.-]+)[/\\]SKILL\.md")

def new_rec(tool, path):
    return {"tool": tool, "file": os.path.basename(path), "start": None, "cwd": None, "model": None,
            "n_user": 0, "n_assistant": 0, "tools": collections.Counter(), "skills": collections.Counter(),
            "slash": collections.Counter(), "subagents": 0, "prompts": [], "interrupts": 0, "mtime": None}

def add_prompt(r, t):
    r["n_user"] += 1
    if len(r["prompts"]) < CAP_PROMPTS_PER_SESSION:
        r["prompts"].append(re.sub(r"\s+", " ", t.strip())[:CAP_PROMPT])

def parse_claude(path):
    r = new_rec("claude", path)
    for line in open_lines(path):
        try: j = json.loads(line)
        except Exception: continue
        ty = j.get("type")
        ts = j.get("timestamp")
        if ts and not r["start"]: r["start"] = ts
        if j.get("cwd") and not r["cwd"]: r["cwd"] = j["cwd"]
        if j.get("isSidechain"): continue
        m = j.get("message") or {}
        if ty == "user" and m.get("role") == "user":
            c = m.get("content")
            t = text_of(c)
            if isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "tool_result" for x in c) and not t.strip():
                continue
            for cm in CMD_RE.findall(t): r["slash"][cm.strip()] += 1
            if "[Request interrupted" in t: r["interrupts"] += 1; continue
            if not is_system_noise(t): add_prompt(r, t)
        elif ty == "assistant":
            r["n_assistant"] += 1
            if m.get("model") and not r["model"]: r["model"] = m["model"]
            c = m.get("content")
            if isinstance(c, list):
                for x in c:
                    if isinstance(x, dict) and x.get("type") == "tool_use":
                        n = x.get("name", "?"); r["tools"][n] += 1
                        inp = x.get("input") or {}
                        if n == "Skill": r["skills"][str(inp.get("skill", "?"))] += 1
                        if n in ("Task", "Agent"): r["subagents"] += 1
    return r

def parse_codex(path):
    r = new_rec("codex", path)
    for line in open_lines(path):
        try: j = json.loads(line)
        except Exception: continue
        ty = j.get("type"); p = j.get("payload") or {}
        if j.get("timestamp") and not r["start"]: r["start"] = j["timestamp"]
        if ty == "session_meta":
            r["cwd"] = p.get("cwd"); continue
        if ty == "turn_context" and not r["model"]:
            r["model"] = p.get("model"); r["cwd"] = r["cwd"] or p.get("cwd")
        if ty != "response_item": continue
        pt = p.get("type")
        if pt == "message" and p.get("role") == "user":
            t = text_of(p.get("content"))
            if is_system_noise(t): continue
            for d in DOLLAR_RE.findall(t): r["skills"]["$" + d] += 1
            add_prompt(r, t)
        elif pt == "message" and p.get("role") == "assistant":
            r["n_assistant"] += 1
        elif pt in ("function_call", "custom_tool_call", "local_shell_call"):
            n = p.get("name") or pt; r["tools"][n] += 1
            a = json.dumps(p.get("arguments", "")) if p.get("arguments") else json.dumps(p.get("action", ""))
            for s in SKILLREAD_RE.findall(a): r["skills"]["read:" + s] += 1
            if "spawn_agent" in n or "subagent" in n: r["subagents"] += 1
    return r

def parse_pi(path):
    r = new_rec("pi", path)
    for line in open_lines(path):
        try: j = json.loads(line)
        except Exception: continue
        if j.get("timestamp") and not r["start"]: r["start"] = j["timestamp"]
        if j.get("cwd") and not r["cwd"]: r["cwd"] = j["cwd"]
        m = j.get("message") if isinstance(j.get("message"), dict) else j
        role = m.get("role")
        if role == "user":
            t = text_of(m.get("content"))
            if not is_system_noise(t):
                for d in re.findall(r"(?<![\w])/skill:([\w-]+)", t): r["skills"]["/skill:" + d] += 1
                add_prompt(r, t)
        elif role == "assistant":
            r["n_assistant"] += 1
            if m.get("model") and not r["model"]: r["model"] = m["model"]
            c = m.get("content")
            if isinstance(c, list):
                for x in c:
                    if isinstance(x, dict) and x.get("type") in ("toolCall", "tool_use"):
                        r["tools"][x.get("name", "?")] += 1
                        a = json.dumps(x.get("arguments") or x.get("input") or "")
                        for s in SKILLREAD_RE.findall(a): r["skills"]["read:" + s] += 1
    return r

jobs = []
jobs += [("claude", p) for p in glob.glob(os.path.join(home, ".claude", "projects", "**", "*.jsonl"), recursive=True)
         if os.sep + "subagents" + os.sep not in p]
jobs += [("codex", p) for d in ("sessions", "archived_sessions")
         for p in glob.glob(os.path.join(home, ".codex", d, "**", "*.jsonl*"), recursive=True)]
jobs += [("pi", p) for p in glob.glob(os.path.join(home, ".pi", "agent", "sessions", "**", "*.jsonl"), recursive=True)]

parsers = {"claude": parse_claude, "codex": parse_codex, "pi": parse_pi}
agg = {t: {"sessions": 0, "sessions_nonworker": 0, "skills_nonworker": collections.Counter(), "user_msgs": 0, "skills": collections.Counter(), "slash": collections.Counter(),
           "tools": collections.Counter(), "subagents": 0, "interrupts": 0, "models": collections.Counter(),
           "cwds": collections.Counter(), "by_month": collections.Counter()} for t in parsers}
fh = {t: open(os.path.join(out, f"digest_{t}.jsonl"), "w", encoding="utf-8") for t in parsers}
for tool, path in jobs:
    try:
        r = parsers[tool](path)
    except Exception as e:
        continue
    if r["n_user"] == 0 and not r["tools"]: continue
    r["mtime"] = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d")
    r["worker_like"] = r["n_user"] <= 1
    a = agg[tool]; a["sessions"] += 1; a["user_msgs"] += r["n_user"]
    if not r["worker_like"]: a["skills_nonworker"].update(r["skills"]); a["sessions_nonworker"] += 1
    a["skills"].update(r["skills"]); a["slash"].update(r["slash"]); a["tools"].update(r["tools"])
    a["subagents"] += r["subagents"]; a["interrupts"] += r["interrupts"]
    if r["model"]: a["models"][r["model"]] += 1
    if r["cwd"]: a["cwds"][r["cwd"]] += 1
    a["by_month"][(r["start"] or r["mtime"])[:7]] += 1
    for k in ("tools", "skills", "slash"): r[k] = dict(r[k])
    fh[tool].write(json.dumps(r, ensure_ascii=False) + "\n")
for f in fh.values(): f.close()
def conv(o):
    if isinstance(o, collections.Counter): return dict(o.most_common(60))
    raise TypeError
json.dump(agg, open(os.path.join(out, "aggregate.json"), "w"), default=conv, indent=1)
print({t: (agg[t]["sessions"], agg[t]["user_msgs"]) for t in agg}, "zst_skipped_no_module:", SKIPPED_ZST)
