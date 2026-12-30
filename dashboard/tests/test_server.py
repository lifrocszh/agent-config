import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server  # noqa: E402


def write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    sk = tmp_path / "home/.claude/skills"
    write(tmp_path / "CLAUDE.md", "# Base\n")
    write(sk / "alpha/SKILL.md", '---\nname: alpha\ndescription: "Does alpha: really."\n---\nUse `beta` and `/gamma-ray` and `scripts/run.sh` and `scripts/gone.sh`.\n```sh\n./scripts/run.sh\n```\n')
    write(sk / "alpha/scripts/run.sh", "echo hi\n")
    write(sk / "beta/SKILL.md", "---\nname: beta\ndescription: B\n---\nSee [notes](./notes.md).\n")
    write(sk / "beta/notes.md", "notes\n")
    write(sk / "synced/managed/SKILL.md", "---\nname: managed\ndescription: M\n---\n")
    write(tmp_path / "home/.claude/skills-archive/old/SKILL.md", "---\nname: old\ndescription: O\n---\n")
    write(tmp_path / ".gitignore", "**/synced/\n")
    for c in (["init", "-q"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(tmp_path), *c], check=True, capture_output=True)
    monkeypatch.setattr(server, "ROOT", tmp_path)
    server.SCAN.fp = None
    server.SCAN.data = None
    return tmp_path


@pytest.fixture
def http(repo):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]

    def call(path, body=None, headers=None):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    yield call
    srv.shutdown()


def test_frontmatter_valid_and_invalid():
    _, errs, _ = server.parse_frontmatter('---\nname: a\ndescription: >\n  folded\n  text\n---\n', "a")
    assert errs == []
    _, errs, _ = server.parse_frontmatter("---\nname: a\ndescription: Use when: x\n---\n", "a")
    assert any("contains `: `" in e for e in errs)
    _, errs, _ = server.parse_frontmatter("---\nname: b\n---\n", "a")
    assert any("description" in e for e in errs) and any("does not match folder" in e for e in errs)
    assert server.parse_frontmatter("no frontmatter", None)[1]
    _, errs, _ = server.parse_frontmatter("---\nname: a\ndescription: d\nmetadata:\n  credits:\n    x: y\n---\n", "a")
    assert errs == []  # nested mapping is not a plain-scalar error


def test_scan_sources_and_refs(repo):
    d = server.SCAN.get()
    by = {s["name"]: s for s in d["skills"]}
    assert by["alpha"]["source"] == "active" and by["managed"]["source"] == "synced" and by["old"]["source"] == "archive"
    assert by["managed"]["managed"] and by["managed"]["git"] == "ignored"
    assert by["alpha"]["git"] == "clean" and by["alpha"]["code_blocks"] == 1
    refs = d["details"][by["alpha"]["id"]]["refs"]
    assert refs["skills"] == ["beta"]
    assert [f["ref"] for f in refs["files"]] == ["scripts/run.sh"]
    assert {u["ref"] for u in refs["unresolved"]} == {"scripts/gone.sh", "/gamma-ray"}
    assert [f["ref"] for f in d["details"][by["beta"]["id"]]["refs"]["files"]] == ["./notes.md"]
    assert d["edges"] == [{"from": "alpha", "to": "beta"}]


def test_git_status_changes(repo):
    (repo / "home/.claude/skills/beta/SKILL.md").write_text("---\nname: beta\ndescription: B2\n---\n")
    write(repo / "home/.claude/skills/newone/SKILL.md", "---\nname: newone\ndescription: n\n---\n")
    by = {s["name"]: s for s in server.SCAN.get()["skills"]}
    assert by["beta"]["git"] == "modified" and by["newone"]["git"] == "untracked"


def test_eval_matching(repo):
    res = repo / "evals/results/s1/arm"
    h = server.skill_hash(repo / "home/.claude/skills/alpha")
    write(res / "a.json", json.dumps({"scenario": "s1", "arm": "x", "stamp": "20260101-000000", "skills": ["alpha"], "skill_hashes": {"alpha": h}}))
    write(res / "b.json", json.dumps({"scenario": "s1", "arm": "x", "stamp": "20250101-000000", "skills": ["beta"], "skill_hashes": {"beta": "stale"}}))
    write(res / "c.json", json.dumps({"scenario": "s1", "arm": "base", "stamp": "20260101-000000", "skills": [], "skill_hashes": {}}))
    write(res / "d.json", "not json")
    write(res / "e.json", json.dumps({"scenario": "s1", "arm": "x", "stamp": "1", "skills": ["gone"], "skill_hashes": {"gone": "h"}}))
    d = server.SCAN.get()
    by = {s["name"]: s for s in d["skills"]}
    assert by["alpha"]["eval"]["state"] == "ok" and by["beta"]["eval"]["state"] == "stale" and by["old"]["eval"]["state"] == "none"
    reasons = " ".join(u["reason"] for u in d["evals"]["unmatched"])
    assert "d.json" in json.dumps(d["evals"]["unmatched"]) and "gone" in reasons
    assert d["evals"]["total"] == 5


def test_save_conflict_and_validation(http, repo):
    sid = "home/.claude/skills/beta/SKILL.md"
    st, d = http("/api/skill?id=" + sid)
    base = d["hash"]
    good = d["text"] + "more\n"
    st, r = http("/api/diff", {"id": sid, "content": good, "base_hash": base})
    assert st == 200 and "+more" in r["diff"] and not r["conflict"] and r["errors"] == []
    (repo / sid).write_text(d["text"] + "external\n")  # someone else edits
    assert http("/api/save", {"id": sid, "content": good, "base_hash": base})[0] == 409
    assert "external" in (repo / sid).read_text()  # not overwritten
    st, _ = http("/api/save", {"id": sid, "content": good, "base_hash": base, "overwrite": True})
    assert st == 200 and (repo / sid).read_text() == good
    bad = "---\nname: wrong\n---\n"
    new_hash = server.sha(good)
    st, r = http("/api/save", {"id": sid, "content": bad, "base_hash": new_hash})
    assert st == 422 and r["errors"] and (repo / sid).read_text() == good
    assert http("/api/save", {"id": sid, "content": bad, "base_hash": new_hash, "allow_invalid": True})[0] == 200
    assert (repo / sid).read_text() == bad


def test_base_prompt_edit_has_no_frontmatter_check(http, repo):
    st, d = http("/api/skill?id=CLAUDE.md")
    assert st == 200 and d["item"] is None and d["base"]["aliases"]
    st, r = http("/api/save", {"id": "CLAUDE.md", "content": "no frontmatter here\n", "base_hash": d["hash"]})
    assert st == 200 and (repo / "CLAUDE.md").read_text() == "no frontmatter here\n"


def test_refuses_unknown_paths_and_bad_origin(http, repo):
    assert http("/api/skill?id=../../etc/passwd")[0] == 404
    assert http("/api/save", {"id": "home/.claude/skills/alpha/scripts/run.sh", "content": "x", "base_hash": ""})[0] == 404
    assert http("/api/file?path=../outside")[0] == 404
    assert http("/api/file?path=.git/HEAD")[0] == 404
    assert http("/api/file?path=home/.claude/skills/alpha/scripts/run.sh")[0] == 200
    assert http("/api/scan", headers={"Host": "evil.example"})[0] == 403
    assert http("/api/save", {"id": "CLAUDE.md", "content": "x", "base_hash": ""}, headers={"Origin": "http://evil.example"})[0] == 403


def test_a_trigger_run_is_not_an_eval_of_the_skill(repo):
    """`trig` installs every skill at once to see which one loads. It must not mark all of them as evaluated."""
    h = {n: server.skill_hash(repo / "home/.claude/skills" / n) for n in ("alpha", "beta")}
    write(repo / "evals/results/trig/c01/a.json", json.dumps({"scenario": "trig", "arm": "c01", "stamp": "20270101-000000", "skills": list(h), "skill_hashes": h}))
    write(repo / "evals/results/s1/x/a.json", json.dumps({"scenario": "s1", "arm": "x", "stamp": "20260101-000000", "skills": ["beta"], "skill_hashes": {"beta": "old"}}))
    by = {s["name"]: s["eval"] for s in server.SCAN.get()["skills"]}
    assert by["alpha"]["state"] == "none" and by["beta"]["state"] == "stale" and by["beta"]["count"] == 1
