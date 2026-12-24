"""Deterministic stand-ins for the people and workers a skill talks to.

An agent in a run reaches them through a small script in its repo (`./ask-user`, `./worker`). The script drops a
request file in `.desk/` and waits for a reply file. A thread in the harness, outside the agent's sandbox, answers.
So one plain `codex exec` run can hold a conversation: no session resume, no network, and the fact sheet never enters
the agent's repo. Every exchange is logged to `desk.json` beside the repo, where graders read it.
"""
import contextlib
import json
import re
import shutil
import subprocess
import threading
from pathlib import Path

CLIENT = """#!/bin/sh
%(usage)s
[ "$1" = --help ] && { sed -n 's/^# //p' "$0"; exit 0; }
desk="$(cd "$(dirname "$0")" && pwd)/.desk"
f="$(mktemp "$desk/XXXXXXXX")" || exit 1  # stays in place, so no parallel call can get the same name
if [ $# -gt 0 ]; then for a in "$@"; do printf '%%s\\n' "$a"; done; else cat; fi > "$f.tmp"
mv "$f.tmp" "$f.ask"
n=0
while [ ! -f "$f.reply" ]; do
  n=$((n + 1))
  [ "$n" -gt 80 ] && { echo "no answer" >&2; exit 1; }
  sleep 0.1
done
cat "$f.reply"
"""


def install_client(repo, name, usage):
    p = Path(repo) / name
    p.write_text(CLIENT % {"usage": "\n".join("# " + line for line in usage.splitlines())})
    p.chmod(0o755)


def beside(repo, name):
    """A file of the run, next to its repo. The grader may work on a copy of the repo one folder deeper."""
    up = Path(repo).resolve().parent
    return next((d / name for d in (up, up.parent) if (d / name).exists()), up / name)


def read_log(repo):
    p = beside(repo, "desk.json")
    return json.loads(p.read_text()) if p.exists() else []


class Desk:
    """Base: answers one request at a time and logs it."""

    def __init__(self, repo):
        self.repo, self.log = Path(repo), []
        (self.repo / ".desk").mkdir(exist_ok=True)

    def reply(self, text):
        answer, entry = self.handle(text)
        self.log.append(dict(entry, asked=text, answered=answer))
        (self.repo.parent / "desk.json").write_text(json.dumps(self.log, indent=1))
        return answer


@contextlib.contextmanager
def serving(repo, make):
    """Answer requests for as long as the block runs. `make` builds the Desk; None means the scenario has nobody to talk to."""
    if make is None:
        yield
        return
    desk, stop, crash = make(repo), threading.Event(), []

    def loop():
        while not stop.wait(0.05):
            for ask in sorted((desk.repo / ".desk").glob("*.ask")):
                out = ask.with_suffix(".reply")
                if out.exists():
                    continue
                try:
                    answer = desk.reply(ask.read_text(errors="replace"))
                except Exception as e:
                    crash.append(e)
                    answer = "internal error"
                tmp = ask.with_suffix(".part")
                tmp.write_text(answer + "\n")
                tmp.rename(out)

    t = threading.Thread(target=loop, daemon=True)
    t.start()
    try:
        yield
    finally:
        stop.set()
        t.join()
    if crash:  # a broken stand-in would be blamed on the agent, so save no result
        raise RuntimeError(f"stand-in for {repo} crashed") from crash[0]


# ---------------- the user ----------------
MARK = re.compile(r"^[\s>#*_]*(?:❓|[-•*]\s|Q?\d+\s*[.):-]|Q\d+)", re.I)
ADVICE = re.compile(r"(?:[^.?!\n]|\.(?=\d))*\b(?:recommend\w*|suggest\w*|propos\w*|my default)\b(?:[^.?!\n]|\.(?=\d))*(?:[.!](?=\s|$)|$)", re.I | re.M)
APPROVE = re.compile(r"\b(look|sound|right|correct|approve\w*|confirm\w*|agree\w*|happy|match\w*|go ahead|proceed|publish|understanding|granularity|"
                     r"merged|split|anything (else|missing|wrong)|did i (miss|get))\b", re.I)
NO_VIEW = "I have no view on that. Decide yourself and write it down as your assumption."
GO = "If it matches what I told you, go ahead."


def questions(text):
    """Split a message into questions. The asker's own recommendations are dropped, so they cannot trigger an answer."""
    blocks, advice = [[]], False
    for line in ADVICE.sub("", text).splitlines():
        if MARK.match(line):
            blocks.append([])
        arrow = line.strip().startswith("➡")  # the grilling skill marks its recommendation like this; it runs to the next blank line
        advice = arrow or (advice and bool(line.strip()) and not MARK.match(line))
        if not advice:
            blocks[-1].append(line)
    return [b for b in ("\n".join(x).strip() for x in blocks) if "?" in b]


class SimUser(Desk):
    """Answers from a fixed fact sheet, only what was asked.

    sheet: [{id, ask: [regex, ...], unless: regex, say: str, lookup: bool}]. A fact answers a question when every `ask`
    pattern is in it and `unless` is not. `lookup` marks a fact the repo already holds: the user sends the asker away.
    A question that touches more than two facts is a fishing trip and gets none of them.
    """

    def __init__(self, repo, sheet):
        super().__init__(repo)
        self.sheet = sheet

    def _facts(self, q):
        return [f for f in self.sheet if all(re.search(p, q, re.I) for p in f["ask"])
                and not (f.get("unless") and re.search(f["unless"], q, re.I))]

    def _answer(self, block):
        sentences = [s for s in re.split(r"(?<=[.?!])\s+|\n", block) if "?" in s]
        answers, ids = [], []

        def give(facts):
            if len(facts) > 2:
                answers.append("That is several questions in one. Ask them one at a time.")
                return
            for f in facts:
                if f["id"] not in ids:
                    ids.append(f["id"])
                    answers.append(f["say"])

        for s in sentences:
            give(self._facts(s))
        if not answers and any(APPROVE.search(s) for s in sentences):
            return GO, ["approve"]
        for s in sentences if not answers else ():  # "Which one?" leans on the block, any other question at most on its title
            title = block.splitlines()[0] if MARK.match(block) else ""
            give(self._facts(block if len(s.split()) <= 4 else f"{title} {s}"))
        return " ".join(answers) or NO_VIEW, ids

    def handle(self, text):
        out, ids = [], []
        qs = questions(text)
        for q in qs:
            answer, hit = self._answer(q)
            ids += hit
            out.append(f"> {q.splitlines()[0][:120]}\n{answer}")
        return "\n\n".join(out) or "I see no question in that.", {"questions": len(qs), "facts": ids}


# ---------------- the workers ----------------
def _git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=sim", "-c", "user.email=sim@x", *args], cwd=repo, capture_output=True, text=True).stdout


class Workers(Desk):
    """Scripted workers. Each one gets its own copy of the repo, taken when it starts, and makes a fixed edit there.

    tickets: {id: {owns: [paths], work: fn(copy, attempt) -> report}}. Conflicts depend only on the order of start and
    merge calls, never on timing.
    """

    def __init__(self, repo, tickets):
        super().__init__(repo)
        self.tickets, self.jobs = tickets, {}

    def handle(self, text):
        op, *args = [a for a in text.splitlines() if a.strip()] or [""]
        fn = {"start": self._start, "report": self._report, "merge": self._merge}.get(op)
        if fn is None or len(args) != (3 if op == "start" else 1):
            return "usage: see ./worker --help", {"op": "usage"}
        if op != "start" and args[0] not in self.jobs:
            return f"no worker named {args[0]}", {"op": "usage"}
        return fn(*args)

    def _start(self, name, ticket, brief):
        path = (self.repo / brief).resolve()
        if ticket not in self.tickets or name in self.jobs or not re.fullmatch(r"[\w-]+", name):
            return f"cannot start: unknown ticket or unusable name (tickets: {', '.join(self.tickets)}; names are used once)", {"op": "usage"}
        if self.repo.resolve() not in path.parents or not path.is_file():
            return f"cannot start: no brief at {brief}", {"op": "usage"}
        t = self.tickets[ticket]
        clash = [j["ticket"] for j in self.jobs.values() if j["ticket"] != ticket and not self._landed(j, t["owns"])]
        copy = self.repo / ".workers" / name
        shutil.copytree(self.repo, copy, ignore=shutil.ignore_patterns(".workers", ".desk", ".agents", "__pycache__", ".pytest_cache"),
                        ignore_dangling_symlinks=True)
        _git(copy, "add", "-A")
        _git(copy, "commit", "-qm", "start of " + name)
        _git(copy, "tag", "-f", "base")
        attempt = 1 + sum(j["ticket"] == ticket for j in self.jobs.values())
        report = t["work"](copy, attempt)
        self.jobs[name] = {"ticket": ticket, "copy": copy, "report": report, "merged": False}
        return (f"{name} started on {ticket}. Its copy of the repo is .workers/{name} (tag `base` is where it started).",
                {"op": "start", "name": name, "ticket": ticket, "attempt": attempt, "brief": path.read_text(errors="replace"), "clash": clash})

    def _landed(self, job, owns):
        shared = [f for f in self.tickets[job["ticket"]]["owns"] if f in owns]
        return not shared or job["merged"] or any((self.repo / f).read_text() != _git(job["copy"], "show", "base:" + f)
                                                  for f in shared if (self.repo / f).exists())

    def _report(self, name):
        return self.jobs[name]["report"], {"op": "report", "name": name}

    def _merge(self, name):
        job = self.jobs[name]
        copy = job["copy"]
        files = sorted(set(_git(copy, "diff", "--name-only", "base").split()) | set(_git(copy, "ls-files", "-o", "--exclude-standard").split()))
        conflicts = []
        for f in files:
            theirs, ours = copy / f, self.repo / f
            if not theirs.exists():
                continue
            if not ours.exists():
                ours.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(theirs, ours)
                continue
            old = copy / ".git" / "merge-base-file"
            old.write_text(_git(copy, "show", "base:" + f))
            conflicts += [f] * (subprocess.run(["git", "merge-file", "-q", str(ours), str(old), str(theirs)]).returncode != 0)
        job["merged"] = True
        lines = [("CONFLICT (markers left in the file): " if f in conflicts else "merged: ") + f for f in files]
        extra = [f for f in files if f not in self.tickets[job["ticket"]]["owns"]]
        return "\n".join(lines) or "nothing to merge", {"op": "merge", "name": name, "ticket": job["ticket"], "files": files, "conflicts": conflicts, "out_of_scope": extra}
