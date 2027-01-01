#!/usr/bin/env python3
"""Local skills monitor for agent-config.

Standard library only. Binds to 127.0.0.1, so it is reachable from this machine only.
Start: python3 dashboard/server.py   (opens Brave; --no-open to skip)
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent  # overridden by --root
HOST = "127.0.0.1"
MAX_FILE = 1_000_000

SOURCES = {  # source -> directory relative to the repo root
    "active": "home/.claude/skills",
    "archive": "home/.claude/skills-archive",
    "study": "home/.claude/skills-study",
}
BASE_PROMPT = "CLAUDE.md"
BASE_ALIASES = ["~/.claude/CLAUDE.md", "~/.codex/AGENTS.md", "~/.pi/agent/AGENTS.md"]
SCRIPT_EXT = {"sh", "py", "js", "ts", "ps1", "rb"}
FILE_EXT = SCRIPT_EXT | {"md", "json", "yaml", "yml", "toml", "txt"}
LOCAL_PREFIXES = ("./", "../", "scripts/", "references/", "agents/", "assets/")
HARNESS_SLASH = {"reload", "fast", "help", "clear", "compact", "model", "init", "loop", "config", "login", "logout"}


# ---------------------------------------------------------------- helpers


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def git(*args: str, check=False) -> str:
    try:
        r = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 or not check else ""


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


# ---------------------------------------------------------------- frontmatter


def parse_frontmatter(text: str, folder: str | None = None):
    """Return (data, errors, warnings). A small YAML subset: scalars, quoted scalars, > and | blocks."""
    errors, warnings, data = [], [], {}
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return data, ["missing opening --- on line 1"], warnings
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return data, ["frontmatter is not closed with ---"], warnings
    i = 1
    while i < end:
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith("#"):
            i += 1
            continue
        m = re.match(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$", ln)
        if not m:
            errors.append(f"line {i + 1}: not a `key: value` line")
            i += 1
            continue
        key, val = m.group(1), m.group(2).strip()
        lineno = i + 1
        i += 1
        cont = []
        while i < end and (lines[i].startswith((" ", "\t")) or not lines[i].strip()):
            cont.append(lines[i].strip())
            i += 1
        cont_text = " ".join(c for c in cont if c)
        if val in (">", ">-", ">+", "|", "|-", "|+"):
            val = cont_text
        elif val[:1] in ('"', "'"):
            q = val[0]
            full = (val + " " + cont_text).strip() if cont_text else val
            if len(full) < 2 or not full.endswith(q):
                errors.append(f"line {lineno}: unterminated {q} quote in `{key}`")
            val = full[1:-1] if len(full) >= 2 else ""
        elif val == "" and cont_text:
            val = cont_text  # nested block mapping or list: kept as text, not checked
        else:
            val = (val + " " + cont_text).strip() if cont_text else val
            if ": " in val or val.endswith(":"):
                errors.append(f"line {lineno}: unquoted value of `{key}` contains `: ` (quote it)")
            if val[:1] in "[{&*!|>%@`":
                errors.append(f"line {lineno}: value of `{key}` starts with a YAML indicator `{val[:1]}` (quote it)")
        if key in data:
            errors.append(f"line {lineno}: duplicate key `{key}`")
        data[key] = val
    for req in ("name", "description"):
        if not data.get(req, "").strip():
            errors.append(f"missing or empty `{req}`")
    if folder and data.get("name") and data["name"] != folder:
        errors.append(f"name `{data['name']}` does not match folder `{folder}`")
    if len(data.get("description", "")) > 1024:
        warnings.append("description is longer than 1024 characters")
    return data, errors, warnings


# ---------------------------------------------------------------- markdown analysis

FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([\w+#.-]*)")


def split_code(text: str):
    """Return (prose_text, blocks). Blocks: {lang, start_line, lines, code}."""
    prose, blocks, cur, fence = [], [], None, None
    for n, ln in enumerate(text.split("\n"), 1):
        m = FENCE.match(ln)
        if cur is None:
            if m:
                fence = m.group(2)
                cur = {"lang": m.group(3), "line": n, "code": []}
                prose.append("")
            else:
                prose.append(ln)
        else:
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) and not m.group(3):
                cur["code"] = "\n".join(cur["code"])
                blocks.append(cur)
                cur = None
            else:
                cur["code"].append(ln)
                prose.append("")
    if cur is not None:  # unterminated fence
        cur["code"] = "\n".join(cur["code"])
        blocks.append(cur)
    return "\n".join(prose), blocks


def strip_frontmatter(text: str) -> str:
    if text.startswith("---"):
        lines = text.split("\n")
        end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if end is not None:
            return "\n".join([""] * (end + 1) + lines[end + 1:])
    return text


def extract_refs(skill_dir: Path, own_name: str, texts: list[str], skill_index: dict):
    """Explicit references from a skill's markdown to skills, scripts and files."""
    skills, files, unresolved = {}, {}, {}
    for text in texts:
        prose, blocks = split_code(strip_frontmatter(text))
        everything = prose + "\n" + "\n".join(b["code"] for b in blocks)
        for tok in re.findall(r"`([^`\n]+)`", prose):
            t = tok.strip()
            m = re.fullmatch(r"/?([a-z][a-z0-9-]*)", t)
            if m:
                name = m.group(1)
                if name in skill_index and name != own_name:
                    skills[name] = True
                elif t.startswith("/") and name not in HARNESS_SLASH and "-" in name:
                    unresolved[f"/{name}"] = "skill"
        for name in re.findall(r"[Ss]kill tool with [\"'`]([a-z][a-z0-9-]*)[\"'`]", prose):
            if name in skill_index and name != own_name:
                skills[name] = True
            elif name != own_name:
                unresolved[name] = "skill"
        cands = set(re.findall(r"`([^`\n]+)`", everything))
        for tgt in re.findall(r"\]\(([^)\s]+)\)", prose):
            if not re.match(r"^[a-z]+:|^#", tgt):
                cands.add(tgt)
        for c in cands:
            c = c.split("#")[0].strip()
            ext = c.rsplit(".", 1)[-1].lower() if "." in c.rsplit("/", 1)[-1] else ""
            if ext not in FILE_EXT or " " in c or any(ch in c for ch in "<>*{}$"):
                continue
            if c.startswith(("/", "~")):
                continue
            target = (skill_dir / c).resolve()
            if target == (skill_dir / "SKILL.md").resolve():
                continue
            try:
                rel = target.relative_to(ROOT.resolve())
            except ValueError:
                continue
            kind = "script" if ext in SCRIPT_EXT else "file"
            if target.is_file():
                files[str(rel)] = {"path": str(rel), "ref": c, "kind": kind}
            elif c.startswith(LOCAL_PREFIXES) or "](" in text and f"]({c})" in text:
                unresolved[c] = kind
    return {
        "skills": sorted(skills),
        "files": sorted(files.values(), key=lambda f: f["path"]),
        "unresolved": [{"ref": k, "kind": v} for k, v in sorted(unresolved.items())],
    }


# ---------------------------------------------------------------- scanning


def skill_hash(d: Path) -> str:
    """Same algorithm as evals/harness.py skill_hash: every file under the folder, sorted."""
    h = hashlib.sha256()
    for f in sorted(d.rglob("*")):
        if f.is_file() and f.name != ".DS_Store" and "__pycache__" not in f.parts:  # the system writes these, nobody edits them
            h.update(f.read_bytes())
    return h.hexdigest()[:10]


def walk_skills(base: Path, source: str, skip: tuple = ()):
    """Yield (source, folder) for every folder that holds a SKILL.md; a skill folder is a leaf."""
    for dirpath, dirnames, filenames in os.walk(base):
        if "SKILL.md" in filenames:
            yield source, Path(dirpath)
            dirnames[:] = []
        else:
            dirnames[:] = sorted(d for d in dirnames if d not in skip)


def find_skill_files():
    out = []
    for source, rel in SOURCES.items():
        base = ROOT / rel
        if base.is_dir():
            out += walk_skills(base, source, skip=("synced",) if source == "active" else ())
    synced = ROOT / SOURCES["active"] / "synced"
    if synced.is_dir():
        out += walk_skills(synced, "synced")
    return out


def git_status_map():
    raw = git("status", "--porcelain=v1", "-z", "--ignored=matching", "--", "home", BASE_PROMPT)
    entries, parts, i = {}, raw.split("\0"), 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if len(e) < 4:
            continue
        xy, path = e[:2], e[3:]
        if xy[0] in "RC":
            i += 1  # skip the original path
        entries[path.rstrip("/")] = xy
    return entries


def git_state_for(path_rel: str, dir_rel: str | None, entries: dict, tracked: set):
    states = set()
    for p, xy in entries.items():
        inside = p == path_rel or (dir_rel and (p == dir_rel or p.startswith(dir_rel + "/"))) or path_rel.startswith(p + "/")
        if not inside:
            continue
        if xy == "!!":
            states.add("ignored")
        elif xy == "??":
            states.add("untracked")
        elif xy[1] in "MDT" or xy[0] == "U" or xy[1] == "U":
            states.add("modified")
        else:
            states.add("staged")
    for s in ("modified", "staged", "untracked", "ignored"):
        if s in states:
            return s
    return "clean" if path_rel in tracked else "unknown"


def load_results():
    """Read evals/results/**/*.json. Returns (by_skill, unmatched, total)."""
    res_dir = ROOT / "evals" / "results"
    by_skill, unmatched, total = {}, [], 0
    if not res_dir.is_dir():
        return by_skill, unmatched, 0
    for f in sorted(res_dir.rglob("*.json")):
        total += 1
        rel = str(f.relative_to(ROOT))
        try:
            r = json.loads(f.read_text())
            scenario, arm, stamp = r["scenario"], r["arm"], r["stamp"]
            skills = r.get("skills") or []
            hashes = r.get("skill_hashes") or {}
            if not isinstance(skills, list) or not isinstance(hashes, dict):
                raise ValueError("skills/skill_hashes have an unexpected shape")
        except (OSError, ValueError, KeyError, TypeError) as e:
            unmatched.append({"path": rel, "reason": f"unreadable or unexpected format: {e}"})
            continue
        entry = {"path": rel, "scenario": scenario, "arm": arm, "stamp": stamp, "model": r.get("model"),
                 "level": r.get("level"), "rep": r.get("rep"), "hashes": hashes}
        if not skills or scenario == "trig":
            continue  # baseline arm: a control, not tied to one skill. trig: every skill installed, to see which one loads
        for s in skills:
            if s in hashes:
                by_skill.setdefault(s, []).append(entry)
            else:
                unmatched.append({"path": rel, "reason": f"lists skill `{s}` but stores no hash for it"})
    return by_skill, unmatched, total


class Scan:
    def __init__(self):
        self.lock = threading.Lock()
        self.fp = None
        self.data = None

    def fingerprint(self) -> str:
        h = hashlib.sha256()
        roots = [ROOT / r for r in SOURCES.values()] + [ROOT / "evals" / "results"]
        for r in roots:
            for dp, dn, fn in os.walk(r):
                dn.sort()
                for name in sorted(fn):
                    p = os.path.join(dp, name)
                    try:
                        st = os.stat(p)
                    except OSError:
                        continue
                    h.update(f"{p}{st.st_mtime_ns}{st.st_size}".encode())
        for p in (ROOT / BASE_PROMPT, ROOT / ".git" / "HEAD", ROOT / ".git" / "index"):
            try:
                h.update(f"{p}{os.stat(p).st_mtime_ns}".encode())
            except OSError:
                pass
        return h.hexdigest()[:12]

    def get(self, force=False):
        with self.lock:
            fp = self.fingerprint()
            if force or fp != self.fp or self.data is None:
                self.data = self.build()
                self.fp = fp
                self.data["fingerprint"] = fp
            return self.data

    def build(self):
        found = find_skill_files()
        index = {}
        for src, d in found:
            index.setdefault(d.name, src)
        entries = git_status_map()
        tracked = set(git("ls-files", "--", "home", BASE_PROMPT).split("\n"))
        by_skill, unmatched, total = load_results()
        skills, graph_edges, details = [], [], {}
        for src, d in found:
            fp = d / "SKILL.md"
            rel = str(fp.relative_to(ROOT))
            drel = str(d.relative_to(ROOT))
            text = read_text(fp)
            fm, errs, warns = parse_frontmatter(text, d.name if src != "synced" else None)
            _, blocks = split_code(text)
            md_texts = [text] + [read_text(p) for p in sorted(d.rglob("*.md")) if p != fp]
            refs = extract_refs(d, d.name, md_texts, index)
            support = [str(p.relative_to(ROOT)) for p in sorted(d.rglob("*")) if p.is_file() and p != fp and p.name != ".DS_Store"]
            name = fm.get("name") or d.name
            state = git_state_for(rel, drel, entries, tracked)
            ev = {"state": "none", "latest": None, "count": 0}
            runs = by_skill.get(d.name, [])
            if runs and src != "synced":
                latest = max(runs, key=lambda e: e["stamp"])
                current = skill_hash(d)
                stale = latest["hashes"].get(d.name) != current
                ev = {"state": "stale" if stale else "ok", "count": len(runs),
                      "latest": {k: latest[k] for k in ("scenario", "arm", "stamp", "model", "path")}}
            item = {
                "id": rel, "name": name, "folder": d.name, "source": src, "path": rel, "description": fm.get("description", ""),
                "git": state, "managed": src == "synced", "eval": ev, "code_blocks": len(blocks),
                "fm_errors": len(errs), "refs_out": len(refs["skills"]), "unresolved": len(refs["unresolved"]),
            }
            skills.append(item)
            details[rel] = {"refs": refs, "support": support, "fm_errors": errs, "fm_warnings": warns}
            for t in refs["skills"]:
                graph_edges.append({"from": d.name, "to": t})
        known = {s["folder"] for s in skills}
        for r in by_skill:  # results that name skills no longer on disk
            if r not in known:
                for e in by_skill[r]:
                    unmatched.append({"path": e["path"], "reason": f"skill `{r}` is not in any skills folder"})
        skills.sort(key=lambda s: (s["source"] != "active", s["source"], s["name"]))
        return {"skills": skills, "details": details, "edges": graph_edges, "base": self.base_info(entries, tracked),
                "evals": {"total": total, "unmatched": unmatched}, "scanned_at": time.time()}

    def base_info(self, entries, tracked):
        fp = ROOT / BASE_PROMPT
        text = read_text(fp) if fp.exists() else ""
        _, blocks = split_code(text)
        aliases = []
        for a in BASE_ALIASES:
            p = Path(os.path.expanduser(a))
            if p.is_symlink() or p.exists():
                same = p.exists() and p.resolve() == fp.resolve()
                aliases.append({"path": a, "state": "alias of CLAUDE.md" if same else "exists but is a different file"})
            else:
                aliases.append({"path": a, "state": "not present on this machine"})
        return {"id": BASE_PROMPT, "path": BASE_PROMPT, "name": "CLAUDE.md (shared base prompt)", "aliases": aliases,
                "git": git_state_for(BASE_PROMPT, None, entries, tracked), "code_blocks": len(blocks),
                "note": "Pi's APPEND_SYSTEM.md is not present; no separate Pi prompt is assumed.",
                "repo_agents_md_is_link": (ROOT / "AGENTS.md").is_symlink()}


SCAN = Scan()


def editable(id_: str):
    """Only discovered SKILL.md files and the base prompt may be read for editing or saved."""
    if id_ == BASE_PROMPT:
        return ROOT / BASE_PROMPT, None
    data = SCAN.get()
    item = next((s for s in data["skills"] if s["id"] == id_), None)
    if not item:
        return None, None
    return ROOT / id_, item


def skill_detail(id_: str):
    path, item = editable(id_)
    if path is None or not path.is_file():
        return None
    text = read_text(path)
    data = SCAN.get()
    if item is None:
        fm_errs, fm_warns, refs, support = [], [], {"skills": [], "files": [], "unresolved": []}, []
    else:
        d = data["details"][id_]
        fm_errs, fm_warns, refs, support = d["fm_errors"], d["fm_warnings"], d["refs"], d["support"]
    _, blocks = split_code(text)
    incoming = sorted({e["from"] for e in data["edges"] if item and e["to"] == item["folder"]})
    log = git("log", "-n", "15", "--date=short", "--format=%h\t%ad\t%s", "--", id_).strip().split("\n")
    return {
        "id": id_, "text": text, "hash": sha(text), "item": item, "base": data["base"] if item is None else None,
        "fm_errors": fm_errs, "fm_warnings": fm_warns, "refs": refs, "incoming": incoming, "support": support,
        "blocks": blocks, "log": [l.split("\t", 2) for l in log if l],
        "git_diff": git("diff", "HEAD", "--", id_),
    }


def validate_for(id_: str, item, content: str):
    if id_ == BASE_PROMPT:
        return [], []
    folder = item["folder"] if item and item["source"] != "synced" else None
    _, errs, warns = parse_frontmatter(content, folder)
    return errs, warns


def unified(old: str, new: str, label: str):
    return "".join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), f"a/{label} (on disk)", f"b/{label} (your edit)"))


def safe_file(rel: str):
    p = (ROOT / rel).resolve()
    try:
        p.relative_to(ROOT.resolve())
    except ValueError:
        return None
    parts = p.relative_to(ROOT.resolve()).parts
    if ".git" in parts or not p.is_file():
        return None
    if not (parts[0] == "home" or len(parts) == 1 or parts[0] in ("evals", "dashboard")):
        return None
    return p


# ---------------------------------------------------------------- http


class Handler(BaseHTTPRequestHandler):
    server_version = "skills-monitor"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else (json.dumps(body) if ctype == "application/json" else body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith("text") or ctype == "application/json" else ""))
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _guard(self):
        """Refuse requests whose Host or Origin is not this loopback server (DNS rebinding, cross-site posts)."""
        port = self.server.server_address[1]
        ok_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.headers.get("Host", "") not in ok_hosts:
            self._send(403, {"error": "bad host"})
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in {f"http://{h}" for h in ok_hosts}:
            self._send(403, {"error": "bad origin"})
            return False
        return True

    def do_GET(self):
        if not self._guard():
            return
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            if u.path == "/":
                return self._send(200, (HERE / "static" / "index.html").read_bytes(), "text/html")
            if u.path == "/api/fingerprint":
                return self._send(200, {"fingerprint": SCAN.fingerprint()})
            if u.path == "/api/scan":
                d = SCAN.get(force=q.get("force") == "1")
                return self._send(200, {k: d[k] for k in ("skills", "base", "evals", "scanned_at", "fingerprint", "edges")})
            if u.path == "/api/skill":
                d = skill_detail(q.get("id", ""))
                return self._send(200 if d else 404, d or {"error": "unknown skill"})
            if u.path == "/api/file":
                p = safe_file(q.get("path", ""))
                if p is None:
                    return self._send(404, {"error": "file not found or outside the repo"})
                if p.stat().st_size > MAX_FILE:
                    return self._send(200, {"path": q["path"], "text": None, "note": "file is larger than 1 MB"})
                raw = p.read_bytes()
                if b"\0" in raw:
                    return self._send(200, {"path": q["path"], "text": None, "note": "binary file"})
                return self._send(200, {"path": q["path"], "text": raw.decode("utf-8", "replace")})
            self._send(404, {"error": "not found"})
        except Exception as e:  # keep the server alive; report to the page
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def do_POST(self):
        if not self._guard():
            return
        if self.headers.get("Content-Type", "").split(";")[0] != "application/json":
            return self._send(415, {"error": "JSON only"})
        try:
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n) or b"{}")
            id_, content = body["id"], body["content"]
            if not isinstance(content, str):
                raise ValueError("content must be a string")
        except (ValueError, KeyError, TypeError) as e:
            return self._send(400, {"error": f"bad request: {e}"})
        path, item = editable(id_)
        if path is None or not path.is_file():
            return self._send(404, {"error": "unknown skill"})
        disk = read_text(path)
        errs, warns = validate_for(id_, item, content)
        conflict = sha(disk) != body.get("base_hash")
        if self.path == "/api/diff":
            return self._send(200, {"diff": unified(disk, content, id_), "errors": errs, "warnings": warns,
                                    "conflict": conflict, "disk_hash": sha(disk), "disk_text": disk if conflict else None,
                                    "managed": bool(item and item["managed"])})
        if self.path == "/api/save":
            if conflict and not body.get("overwrite"):
                return self._send(409, {"error": "file changed on disk since you opened it", "disk_hash": sha(disk), "disk_text": disk})
            if errs and not body.get("allow_invalid"):
                return self._send(422, {"error": "frontmatter has errors", "errors": errs})
            with open(path, "w", encoding="utf-8", newline="") as f:  # in place: keeps links and the inode
                f.write(content)
            SCAN.get(force=True)
            return self._send(200, {"saved": True, "hash": sha(content), "errors": errs})
        self._send(404, {"error": "not found"})


def open_brave(url: str):
    if sys.platform == "darwin":
        cmds = [["open", "-a", "Brave Browser", url]]
    elif sys.platform.startswith("win"):
        cmds = [["cmd", "/c", "start", "", "brave", url]]
    else:
        cmds = [["brave-browser", url], ["brave", url]]
    for c in cmds:
        try:
            if subprocess.run(c, capture_output=True, timeout=15).returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            continue
    return False


def main():
    global ROOT
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--root", default=str(ROOT), help="agent-config repo root")
    ap.add_argument("--no-open", action="store_true")
    a = ap.parse_args()
    ROOT = Path(a.root).resolve()
    srv = ThreadingHTTPServer((HOST, a.port), Handler)
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"Skills monitor on {url} (this machine only). Ctrl-C to stop.")
    if not a.no_open and not open_brave(url):
        print("Could not open Brave; open the URL above in Brave yourself.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
