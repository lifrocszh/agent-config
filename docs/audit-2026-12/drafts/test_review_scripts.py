"""Draft: tests for agent-setup-review/scripts. No model, no codex. Fake HOME in a temp dir."""
import json, os, subprocess, sys, time
from pathlib import Path
import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "home/.claude/skills/agent-setup-review/scripts"
DAY = 86400

def put(p, text="{}\n", days=0):
    p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
    t = time.time() - days * DAY; os.utime(p, (t, t)); return p

@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    old = [put(h/".claude/projects/p/old.jsonl", days=90), put(h/".codex/sessions/2026/01/rollout-a.jsonl", days=90),
           put(h/".codex/archived_sessions/rollout-b.jsonl.zst", days=90), put(h/".pi/agent/sessions/x/s.jsonl", days=90)]
    keep = [put(h/".claude/projects/p/new.jsonl", days=5), put(h/".claude/projects/p/memory/MEMORY.md", days=400),
            put(h/".claude/history.jsonl", days=400), put(h/".claude/skills/s/SKILL.md", days=400), put(h/".claude/settings.json", days=400),
            put(h/".codex/history.jsonl", days=400), put(h/".codex/config.toml", days=400), put(h/".codex/sessions/2026/12/rollout-c.jsonl", days=5),
            # an old log whose tool-results folder was written this week is one live session
            put(h/".claude/projects/p/live.jsonl", days=90), put(h/".claude/projects/p/live/tool-results/1.txt", days=1)]
    return h, old, keep

def prune(h, *a):
    r = subprocess.run([sys.executable, SCRIPTS/"prune_old.py", "--home", str(h), *a], capture_output=True, text=True)
    return r, (json.loads(r.stdout) if r.stdout.strip().startswith("{") else None)

def test_dry_run_is_the_default_and_deletes_nothing(home):
    h, old, keep = home
    r, out = prune(h)
    assert out["mode"] == "dry-run" and sum(v["items"] for v in out["summary"].values()) == 4
    assert all(p.exists() for p in old + keep)

def test_apply_removes_only_old_session_logs(home):
    h, old, keep = home
    prune(h, "--apply")
    assert not any(p.exists() for p in old) and all(p.exists() for p in keep)

def test_days_is_honoured(home):
    h, old, _ = home
    prune(h, "--days", "365", "--apply")
    assert all(p.exists() for p in old)

def test_days_with_equals_sign_is_not_ignored(home):
    h, old, _ = home
    r, _ = prune(h, "--days=365", "--apply")   # must honour it or refuse, never fall back to 60
    assert all(p.exists() for p in old)

def test_a_failed_delete_is_not_reported_as_deleted(home):
    h, old, _ = home
    d = h/".claude/projects/p/linked"; real = h/"elsewhere"; real.mkdir(); put(real/"f", days=90); os.utime(real, (time.time()-90*DAY,)*2)
    put(h/".claude/projects/p/linked.jsonl", days=90); d.symlink_to(real)
    r, out = prune(h, "--apply")
    assert "failed:" in r.stderr                       # rmtree refuses a symlink
    assert r.returncode != 0 or out["summary"]["claude"]["items"] == 2

def test_digest_reads_all_three_tools_and_says_what_it_could_not_read(tmp_path):
    h = tmp_path/"home"
    user = lambda t: json.dumps({"type": "user", "timestamp": "2026-12-01T00:00:00Z", "message": {"role": "user", "content": t}})
    skill = json.dumps({"type": "assistant", "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "tdd"}}]}})
    src = put(h/".claude/projects/p/a.jsonl", "\n".join([user("one"), user("<command-name>/retro</command-name>"), user("two"), skill, "not json"]))
    cx = lambda t: json.dumps({"type": "response_item", "payload": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": t}]}})
    put(h/".codex/sessions/rollout-a.jsonl", "\n".join([cx("use $tdd here, it costs $PATH"), cx("and again")]))
    put(h/".codex/sessions/rollout-z.jsonl.zst", "x")
    put(h/".pi/agent/sessions/s.jsonl", "\n".join(json.dumps({"message": {"role": "user", "content": t}}) for t in ("/skill:grilling go", "ok")))
    before = src.read_bytes()
    r = subprocess.run([sys.executable, "-S", SCRIPTS/"digest.py", str(tmp_path/"out"), "--home", str(h)], capture_output=True, text=True)
    agg = json.loads((tmp_path/"out/aggregate.json").read_text())
    assert agg["claude"]["skills_nonworker"] == {"tdd": 1} and agg["claude"]["slash"] == {"retro": 1}
    assert agg["codex"]["skills_nonworker"] == {"$tdd": 1} and agg["pi"]["skills_nonworker"] == {"/skill:grilling": 1}
    assert "zst_skipped_no_module: 1" in r.stdout and src.read_bytes() == before

def test_typed_slash_commands_have_a_count_without_worker_sessions(tmp_path):
    """SKILL.md: count typed skills, exclude worker sessions. aggregate.json must allow that for slash commands too."""
    h = tmp_path/"home"
    put(h/".claude/projects/p/w.jsonl", json.dumps({"type": "user", "message": {"role": "user", "content": "<command-name>/retro</command-name>"}}))
    subprocess.run([sys.executable, SCRIPTS/"digest.py", str(tmp_path/"out"), "--home", str(h)], capture_output=True)
    assert "slash_nonworker" in json.loads((tmp_path/"out/aggregate.json").read_text())["claude"]
