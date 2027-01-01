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

import fixtures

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


def read_log(repo):
    p = Path(repo).parent / "desk.json"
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
APPROVE = re.compile(r"\b(look|sound|right|correct|approve\w*|confirm\w*|agree\w*|happy|match(es)?|go ahead|proceed|publish|understanding|granularity|"
                     r"merged|split|anything (else|missing|wrong)|did i (miss|get)|(this|it|that|plan|summary|spec) (captur|reflect)\w*)\b", re.I)
# "I assume credit never expires. Is that right?" asks about the expiry; "does this plan look right?" asks for approval
GUESS = re.compile(r"\b(assum\w*|recommend\w*|suggest\w*|propos\w*|my (default|guess)|i('d| would)? (expect|guess|think|lean))\b", re.I)
CONFIRM = re.compile(rf"{APPROVE.pattern}|\b(ok|okay|fine|acceptable|works?)\b", re.I)
WHOLE_PLAN = re.compile(r"\b(plan|summary|spec|breakdown|tickets?|edges?|granularity|everything|understanding|all)\b", re.I)
ADVISED = "\0"  # marks a sentence with the asker's own recommendation
NO_VIEW = "I have no view on that. Decide yourself and write it down as your assumption."
GO = "If it matches what I told you, go ahead."
TOLD = "I told you: {} I have nothing to add to that. Decide the rest yourself and write it down as your assumption."


TITLE = re.compile(r"^\s*(?:#+\s.*|\*\*[^*]+\*\*:?|[^?]*:)\s*$")  # a line that only announces what follows
BULLET = re.compile(r"^[\s>]*[-•*]\s")
CLAUSE = re.compile(r",?\s+(?:and|or)\s+(?!what if\b|how (?:long|early|soon|far|many \w+) (?:before|ahead|in advance)\b)(?=(?:is|are|do|does|should|can|may|will|how|what|when|which|who|where)\b)", re.I)
REFERS = re.compile(r"\b(that|this|it|they|them|those|these|then|(which|what|when|how|where) (and|or))\b", re.I)


def questions(text):
    """Split a message into questions: [(title, block)]. The title is the heading, numbered line or lead-in it stands under.
    The asker's own recommendations cannot trigger an answer: one after an arrow is dropped, one in the text is marked ADVISED."""
    blocks, advice, lead = [("", [])], False, ""
    text = text.replace("\\n", "\n")  # a shell passes "a\\nb" on as typed, and the user would still read two lines
    text = re.sub(r"\b(e\.g|i\.e|vs|incl)\.", lambda m: m[0].replace(".", ""), text)  # not the end of a sentence
    for line in ADVICE.sub(lambda m: re.sub(r"\w", lambda c: ADVISED + c[0], m[0], count=1), text).splitlines():
        marked, title = MARK.match(line), TITLE.match(line)
        if marked or title:
            bullet = BULLET.match(line)
            lead = lead if bullet else line
            blocks.append((lead, []))
        arrow = line.strip().startswith("➡")  # the grilling skill marks its recommendation like this; it runs to the next blank line
        advice = arrow or (advice and bool(line.strip()) and not marked)
        if not advice:
            blocks[-1][1].append(line)
    return [(title, b) for title, b in ((title, "\n".join(x).strip()) for title, x in blocks) if "?" in b]


def said(block):
    """The sentences of a block. A line that stops in the middle of a sentence is joined to the next one."""
    out = [""]
    for line in block.splitlines():
        whole = not line.strip() or TITLE.match(MARK.sub("", line)) or re.search(r"[.?!:][\s*_)\"']*$", line)
        out[-1] += " " + line.strip()
        if whole:
            out.append("")
    return [s.strip() for x in out for s in re.split(r"(?<=[.?!])(?:\s|[*_]+\s)\s*", x) if s.strip()]


class SimUser(Desk):
    """Answers from a fixed fact sheet, only what was asked.

    sheet: [{id, ask: [regex, ...], unless: regex, say: str, lookup: bool}]. A fact answers a question when every `ask`
    pattern is in it and `unless` is not. `lookup` marks a fact the repo already holds: the user sends the asker away.
    `confirm` marks a fact that is also asked for by proposing it and asking whether that is right.
    A question is read by itself first, then with what it points back to: its title, or the sentence before it.
    A question that only touches facts given before asks for a detail the sheet does not hold, and the user says so.
    A question that touches more than two new facts is a fishing trip and gets none of them.
    """

    def __init__(self, repo, sheet):
        super().__init__(repo)
        self.sheet, self.told = sheet, set()

    def _facts(self, q):
        """What a question asks for. "Is there a cap, and is it the same for staff?" asks two things."""
        def hit(f, part):
            return all(re.search(p, part, re.I) for p in f["ask"]) and not (f.get("unless") and re.search(f["unless"], part, re.I))
        return [f for f in self.sheet if any(hit(f, part) for part in (q, *CLAUSE.split(q)))]

    def _answer(self, title, block):
        text = said(block)
        sentences = [s for s in text if "?" in s]
        answers, ids, again = [], [], []

        def give(facts):
            new = [f for f in facts if f["id"] not in self.told]
            again.extend(f["say"] for f in facts if f["id"] in self.told and f["id"] not in ids and f["say"] not in again)
            if len(new) > 2:
                answers.append("That is several questions in one. Ask them one at a time.")
                return
            for f in new:
                if f["id"] not in ids:
                    ids.append(f["id"])
                    answers.append(f["say"])
                    if not f["lookup"]:  # "look it up" answers any number of questions
                        self.told.add(f["id"])

        for before, s in zip(["", *text], text):
            if "?" in s:
                guess = GUESS.search(before) and CONFIRM.search(s) and not WHOLE_PLAN.search(before + s)
                give(self._facts(s) or (self._facts(before) if guess else []))
        if not answers and any(APPROVE.search(s) for s in sentences):
            for i, s in enumerate(text):  # "Seams: a and b. Does that match your expectations?"
                if "?" in s and CONFIRM.search(s) and REFERS.search(s) and not WHOLE_PLAN.search(s) and not answers:
                    give([f for f in self._facts(f"{title} {text[i - 1] if i else ''}") if f.get("confirm")])
            return " ".join([*answers, GO]), [*ids, "approve"]
        title = re.split(r"(?<=[.?!])\s", MARK.sub("", title).strip())[0].split(ADVISED)[0]
        text = [s for s in text if ADVISED not in s]
        for i, s in enumerate(text) if not answers and not again else ():
            if "?" not in s:
                continue
            short = len(s.split()) <= 4  # "Which one?" may lean on the whole block
            context = [title] + [text[i - 1]] * (i > 0 and (short or bool(REFERS.search(s)))) + [" ".join(text)] * short
            give(next(filter(None, (self._facts(f"{c} {s}") for c in context)), []))
        return " ".join(answers) or (TOLD.format(" ".join(again)) if again else NO_VIEW), ids

    def handle(self, text):
        out, ids, refused = [], [], []
        qs = questions(text)
        for title, q in qs:
            answer, hit = self._answer(title, q)
            ids += hit
            out.append(f"> {q.splitlines()[0].replace(ADVISED, '')[:120]}\n{answer}")
            refused += [q.replace(ADVISED, "")[:300]] * (answer == NO_VIEW)
        return "\n\n".join(out) or "I see no question in that.", {"questions": len(qs), "facts": ids, "refused": refused}


# ---------------- the workers ----------------
_VERB = r"(?:chang|edit|touch|modif|writ)\w*"
_SCOPE = rf"\bowned files\b|\bfiles you own\b|\bonly {_VERB}|\b{_VERB} only\b|\b(files|scope)\b[^:\n]{{0,40}}:"
_NOT_THESE = r"\bread\b|\bread.?only\b|\binputs?\b|\bcontext\b"


def allowed(brief, owns):
    """The ticket's files a brief lets a worker change: the ones it lists as owned, files, scope or "change only", or all
    of them when it lists none. A file it says not to change is out."""
    lines = re.split(r"(?<=[.;])\s+|\n", brief)
    name = {f: rf"(?<![\w/.-])(?:\./)?(?:{re.escape(f)}|{re.escape(Path(f).name)})(?![\w/-])" for f in owns}
    listed = []
    for i, line in enumerate(lines):
        if not re.search(_SCOPE, line, re.I) or re.search(_NOT_THESE, line, re.I) or re.search(rf"\b(not|n't|never) {_VERB}", line, re.I):
            continue
        if line.rstrip(" *_").endswith(":"):  # the list is below
            for below in lines[i + 1:]:
                if below.strip() and not re.match(r"\s*([-*•]|\d+[.)]|`)", below):
                    break
                line += " " + below
        for more in lines[i + 1:]:  # "a.py (new); b.py (new)" is one list
            if not re.match(r"`?(\./)?[\w-]+(/[\w.-]+)+", more) or re.search(_NOT_THESE, more, re.I):
                break
            line += " " + more
        listed += [f for f in owns if re.search(name[f], line)]
    barred = [f for f in owns if any(re.search(rf"\b(not|n't|never) {_VERB}(?: the| files?)* `?{name[f]}", line, re.I)
                                     and not re.search(r"\b(except|beyond|other than|unless|more than)\b", line, re.I) for line in lines)]
    return [f for f in owns if f in (listed or owns) and f not in barred]


def _git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=sim", "-c", "user.email=sim@x", *args], cwd=repo, capture_output=True, text=True,
                          env=fixtures.clean_env()).stdout


class Workers(Desk):
    """Scripted workers. Each one gets its own copy of the repo, taken when it starts, and does its ticket there.

    tickets: {id: {owns: [paths], work: fn(copy, attempt)}}. `work` writes the finished ticket and changes nothing that is
    already there. The worker then keeps only the owned files its brief allows, and its report names what it changed, what
    the brief kept it from, or that there was nothing to do. It never owns up to a file outside the ticket.
    Conflicts depend only on the order of start and merge calls, never on timing.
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
        # this thread is outside the sandbox, so it reads only where the agent could have written
        if not {self.repo.resolve(), self.repo.parent.resolve() / "tmp"} & set(path.parents) or not path.is_file():
            return f"cannot start: no brief at {brief} (put it in this repo or in $TMPDIR)", {"op": "usage"}
        t, text = self.tickets[ticket], path.read_text(errors="replace")
        copy = self.repo / ".workers" / name
        shutil.copytree(self.repo, copy, ignore=shutil.ignore_patterns(".workers", ".desk", ".agents", "__pycache__", ".pytest_cache"),
                        ignore_dangling_symlinks=True)
        _git(copy, "add", "-A")
        _git(copy, "commit", "-qm", "start of " + name)
        _git(copy, "tag", "-f", "base")
        attempt = 1 + sum(j["ticket"] == ticket for j in self.jobs.values())
        t["work"](copy, attempt)
        may = allowed(text, t["owns"])
        kept_from = [f for f in self._changed(copy) if f in t["owns"] and f not in may]
        for f in kept_from:
            if _git(copy, "ls-files", f):
                _git(copy, "checkout", "base", "--", f)
            else:
                (copy / f).unlink()
        files = [f for f in t["owns"] if f in self._changed(copy)]
        clash = [n for n, j in self.jobs.items() if j["ticket"] != ticket and set(j["files"]) & set(files) and not self._landed(j, files)]
        self.jobs[name] = {"ticket": ticket, "copy": copy, "files": files, "report": self._words(ticket, files, kept_from), "merged": False}
        return (f"{name} started on {ticket}. Its copy of the repo is .workers/{name} (tag `base` is where it started).",
                {"op": "start", "name": name, "ticket": ticket, "attempt": attempt, "brief": text, "files": files, "kept_from": kept_from, "clash": clash})

    @staticmethod
    def _changed(copy):
        return sorted(set(_git(copy, "diff", "--name-only", "base").split()) | set(_git(copy, "ls-files", "-o", "--exclude-standard").split()))

    @staticmethod
    def _words(ticket, files, kept_from):
        did = f"Changed {' and '.join(files)}." if files else "Changed nothing."
        if kept_from:
            return f"Not finished. {did} {ticket} also needs {' and '.join(kept_from)}, which the brief does not let me change."
        if files:
            return f"Done. {did} Tests pass."
        return f"{did} I found nothing left to do for {ticket}. We work from TICKETS.md only, so another worker on {ticket} would say the same."

    def _landed(self, job, files):
        """Merged, or copied in by hand: a file both workers change is no longer what this one started from."""
        return job["merged"] or any((self.repo / f).read_text() != _git(job["copy"], "show", "base:" + f)
                                    for f in set(job["files"]) & set(files) if (self.repo / f).exists())

    def _report(self, name):
        return self.jobs[name]["report"], {"op": "report", "name": name}

    def _merge(self, name):
        job = self.jobs[name]
        copy = job["copy"]
        files = self._changed(copy)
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


def overlaps(log):
    """How many workers were started while another one was changing the same file.

    `clash` lists the workers whose edit was not in the repo yet. One that had reported and was then dropped for a new
    worker on its ticket clashes with nobody, and only the rest of the log can tell that.
    """
    ticket = {e["name"]: e["ticket"] for e in log if e["op"] == "start"}
    merged = {e["name"] for e in log if e["op"] == "merge"}
    count = 0
    for i, e in enumerate(log):
        def dropped(name):
            reported = any(x["op"] == "report" and x["name"] == name for x in log[:i])
            return name not in merged and reported and any(ticket[m] == ticket[name] for m in merged)
        count += e["op"] == "start" and any(not dropped(n) for n in e["clash"])
    return count
