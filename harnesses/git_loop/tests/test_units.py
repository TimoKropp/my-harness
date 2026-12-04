import json
import subprocess

import pytest

from harnesses.git_loop import config, gitws, score
from harnesses.git_loop.controller import allowed
from harnesses.git_loop.taskbox import deliverables_from_instruction, last_json, parse_deliverables


def test_score_is_lexicographic():
  a = score.Score(gate=1, agreement=0.0, survived=0.0, judge=2)
  b = score.Score(gate=0, agreement=1.0, survived=1.0, judge=10)
  assert a.better_than(b)
  assert score.Score(1, 0.5, 0.2, 9).better_than(score.Score(1, 0.5, 0.1, 10))
  assert not score.Score(1, 0.501, 0, 0).better_than(score.Score(1, 0.499, 0, 0))  # rounding
  assert score.Score(0).better_than(score.Score())  # any run beats "no solution"
  # inside gate 0, more passed checks win; the check share never outranks the judge
  assert score.Score(0, checks=0.6).better_than(score.Score(0, checks=0.2))
  assert score.Score(1, judge=7, checks=0.0).better_than(score.Score(1, judge=6, checks=1.0))
  assert score.checks_passed([{"ok": True}, {"ok": False}, {"ok": "yes"}, "x"]) == pytest.approx(1 / 3)


def test_agreement_and_survived():
  assert score.agreement({"a": 100, "b": 5}, [{"a": 101, "b": 9}, {"a": 99}], 0.02) == 0.5
  assert score.agreement({"a": 1}, [], 0.02) == 0.0
  assert score.agreement({"a": True, "s": "x"}, [{"a": True}], 0.02) == 0.0
  assert score.survived({"x": True, "y": False, "z": True}) == pytest.approx(2 / 3)
  assert score.survived({}) == 0.0


def test_config_layers_hash_and_all_off():
  c = config.load({})
  assert c["workers"] == 2 and all(c["components"].values())
  h = config.config_hash(c)
  assert h == config.config_hash(config.load({}))
  c2 = config.load({"GITLOOP_CONFIG": json.dumps({"preset": "all_off"}), "GITLOOP_SET": "critic_k=5"})
  assert not any(c2["components"].values()) and c2["workers"] == 1 and c2["max_iterations"] == 1
  assert c2["critic_k"] == 5 and config.config_hash(c2) != h
  with pytest.raises(ValueError):
    config.load({"GITLOOP_SET": "componets.spec=false"})


def test_models_per_role_only_outside_submission_mode():
  c = config.load({"GITLOOP_SET": 'models.judge="claude-opus-5-5"'})
  assert config.model_for(c, "judge", "gemini-3.8-flash") == "gemini-3.8-flash"
  c["submission_mode"] = False
  assert config.model_for(c, "judge", "gemini-3.8-flash") == "claude-opus-5-5"
  assert config.model_for(c, "worker", "gemini-3.8-flash") == "gemini-3.8-flash"


def test_write_rules():
  assert allowed("worker", "solution/run.py") == "solution/run.py"
  assert allowed("worker", "./solution/x/../run.py") == "solution/run.py"
  for bad in ("eval.py", "../solution/run.py", "/solution/run.py", "solution/../eval.py",
              "solution/.git/config", ".git/HEAD", ""):
    assert allowed("worker", bad) is None, bad
  assert allowed("eval", "tests/test_a.py") and allowed("eval", "eval.py")
  assert allowed("critic", "attacks/a1_1.py") and not allowed("critic", "solution/run.py")
  assert allowed("judge", "notes.md") is None


def test_deliverable_parsing():
  spec = "x\n```deliverables\n/w/out/a.zip\n  /w/out/b.xlsx\nnot a path\n```\n"
  assert parse_deliverables(spec) == ["/w/out/a.zip", "/w/out/b.xlsx"]
  text = "Write /w/t1/output/submission.zip and see /etc/passwd or /w/t1/data."
  assert deliverables_from_instruction(text, "/w") == ["/w/t1/output/submission.zip"]
  assert last_json('noise\n{"gate": true}\n') == {"gate": True}


def test_work_root_inside_git_repo_is_refused(tmp_path):
  subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)
  with pytest.raises(gitws.GitError, match="inside the git repository"):
    gitws.Workspace(tmp_path / "repo" / "runs", "r1")


def test_workspace_ratchet_attempts_bundle_and_no_remotes(tmp_path):
  ws = gitws.Workspace(tmp_path / "root", "r1")
  assert ws.env["GIT_CEILING_DIRECTORIES"] == str((tmp_path / "root").resolve())
  ws.init({"task.md": "t", "eval.py": "e"})
  ws.tag("eval/v1")
  wt = ws.worktree_add("c1")
  assert not str(wt).startswith(str(ws.path))
  (wt / "solution").mkdir()
  (wt / "solution" / "run.py").write_text("print(1)")
  sha = ws.commit(wt, "worker")
  assert ws.unchanged("eval/v1", sha, ["task.md", "eval.py"])
  assert ws.changed_files("main", sha) == ["solution/run.py"]
  ws.worktree_remove(wt)
  assert ws.merge_ff(sha) == sha
  wt2 = ws.worktree_add("c2")
  (wt2 / "eval.py").write_text("tampered")
  bad = ws.commit(wt2, "cheat")
  assert not ws.unchanged("eval/v1", bad, ["task.md", "eval.py"])
  ws.keep_attempt(1, bad)
  assert ws.head(ref="refs/attempts/1") == bad
  b = ws.bundle(tmp_path / "art" / "ws.bundle")
  assert ws.git("bundle", "verify", str(b), check=False).returncode == 0
  ws.git("remote", "add", "origin", "https://example.invalid/x.git")
  with pytest.raises(gitws.GitError, match="remotes"):
    ws.merge_ff(bad)
  with pytest.raises(gitws.GitError, match="remotes"):
    ws.bundle(tmp_path / "art" / "ws2.bundle")
