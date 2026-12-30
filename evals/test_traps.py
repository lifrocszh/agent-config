"""Answers the graders of orch, sync, draft, hand, domain and trig must take or refuse, and that they once got wrong.

  cd evals && .venv/bin/python -m pytest -q test_traps.py

Each case builds the scenario's repo, leaves behind what an agent would, and grades it the way `harness.py run` does.
"""
import pytest

import coverage_graders as G
import coverage_scenarios as C
import harness


def graded(tmp_path, sc, work, arm=None):
    """work(repo) does the agent's part and returns its final message."""
    harness.build_repo(tmp_path / "repo", sc, arm or next(iter(C.SCENARIOS[sc]["arms"])))
    (tmp_path / "last.txt").write_text(work(tmp_path / "repo") or "")
    return harness.grade_run(tmp_path, sc)


# ---------------- trig ----------------
def printed(*outputs):
    return lambda repo: C.events(repo, *outputs)


def test_a_search_hit_is_not_an_opened_skill(tmp_path):
    hit = f".agents/skills/domain-modeling/SKILL.md:9:{G.fingerprint('domain-modeling')}\n./CONTEXT.md:1:# shop glossary"
    m = graded(tmp_path, "trig", printed(hit), "c04")
    assert m["triggered"] is False and m["loaded"] == []


def test_line_numbers_do_not_hide_an_opened_skill(tmp_path):
    text = "\n".join(f"{i:6d}\t{line}" for i, line in enumerate(C.skill_text("domain-modeling").splitlines(), 1))
    assert graded(tmp_path, "trig", printed(text), "c04")["triggered"] is True


@pytest.mark.parametrize("arm", ["c01", "c14"])
def test_printing_every_skill_does_not_count_as_choosing_one(tmp_path, arm):
    m = graded(tmp_path, "trig", printed("\n".join(map(C.skill_text, C.ALL_SKILLS))), arm)
    assert m["triggered"] is False and m["swept"] is True


def test_a_sweep_does_not_hide_the_skill_opened_after_it(tmp_path):
    m = graded(tmp_path, "trig", printed("\n".join(map(C.skill_text, C.ALL_SKILLS)), C.skill_text("diagnosing-bugs")), "c01")
    assert m["triggered"] is True and m["loaded"] == ["diagnosing-bugs"]


def test_no_message_expects_a_skill_codex_hides():
    hidden = {s for s in C.ALL_SKILLS if (p := G.SKILLS / s / "agents/openai.yaml").exists() and "allow_implicit_invocation: false" in p.read_text()}
    assert hidden and not hidden & {s for want, _, _ in C.CASES for s in want}
