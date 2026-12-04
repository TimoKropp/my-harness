import json
import subprocess

import pytest

from harnesses.git_loop import config, gitws, score, specbook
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
  # weighted by importance: P1 x3, P2 x2, P3 x1
  assert score.checks_passed([{"ok": True, "importance": 1}, {"ok": False, "importance": 3}]) == 0.75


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
  # spec and checks only through spec_add / add_check; eval.py is generated
  assert allowed("eval", "tests/test_a.py") is None and allowed("spec", "spec.md") is None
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


def test_specbook_ranks_items_and_renders_runbook():
  b = specbook.SpecBook()
  b.add(1, "deliverable", "/w/out/a.zip (named in the task)", source="controller")
  assert b.add(3, "assumption", "x")[0] == 2
  assert b.add(1, "requirement", "must hold")[0] == 2   # goes before the P3 item
  assert b.add(2, "value", "v in m")[0] == 3
  assert b.add(9, "weird-kind", "clamped")[1]["importance"] == 3
  assert b.add(1, "deliverable", "/w/out/a.zip again")[0] is None
  assert b.add(1, "deliverable", "relative/path.zip")[0] is None
  assert [it["importance"] for it in b.items] == [1, 1, 2, 3, 3]
  md = b.render()
  assert "```deliverables\n/w/out/a.zip\n```" in md and md.index("[P2]") < md.index("[P3]")
  assert specbook.check_filename(1, 3, "Sheets present!") == "tests/check_P1_03_sheets_present.py"


def weighted_cfg(**score_over):
  cfg = config.load({})
  cfg["score"] = {**cfg["score"], **score_over}
  return cfg


def test_weighted_scheme_is_continuous_and_ignores_noise():
  sch = score.Scheme(weighted_cfg())
  a = sch.finish(score.Score(gate=1, agreement=0.5, survived=0.0, judge=7, checks=0.8))
  b = sch.finish(score.Score(gate=1, agreement=0.5, survived=0.0, judge=7.5, checks=0.8))
  assert b.progress - a.progress == pytest.approx(0.015)
  assert sch.better(b, a) and not sch.better(a, b)
  tiny = sch.finish(score.Score(gate=1, agreement=0.5, survived=0.0, judge=7, checks=0.81))
  assert not sch.better(tiny, a)  # below min_gain
  assert sch.better(sch.finish(score.Score(gate=1)), sch.finish(score.Score(gate=0, checks=1, judge=10)))
  assert sch.key(a) == (1, round(a.progress, 3))
  # switched-off components drop out and the weights are renormalised
  cfg = weighted_cfg()
  cfg["components"] = {**cfg["components"], "judge": False, "critic": False, "agreement": False}
  only = score.Scheme(cfg)
  assert only.finish(score.Score(gate=1, checks=0.5)).progress == pytest.approx(0.5)


def test_partial_credit_and_continuous_agreement():
  checks = [{"importance": 1, "ok": True}, {"importance": 2, "ok": False, "score": 0.5},
            {"importance": 3, "ok": False, "score": 1.0}]
  assert score.checks_passed(checks) == pytest.approx(3 / 6)
  assert score.checks_passed(checks, partial=True) == pytest.approx((3 + 1 + 0.99) / 6)
  assert score.checks_passed(checks, partial=True, importance=1) == 1.0
  assert score.closeness(100, 102, 0.02) == pytest.approx(2 ** -(2 / 102 / 0.02))
  assert score.agreement({"a": 100.0}, [{"a": 104.0}], 0.02) == 0.0
  assert 0.2 < score.agreement({"a": 100.0}, [{"a": 104.0}], 0.02, continuous=True) < 0.3  # 2**-(0.0385/0.02)


def test_generated_eval_reads_score_lines(tmp_path):
  (tmp_path / "out").mkdir()
  (tmp_path / "tests").mkdir()
  (tmp_path / "tests" / "check_P2_01_rows.py").write_text("print('SCORE 0.75'); raise SystemExit(1)")
  (tmp_path / "eval.py").write_text(specbook.render_eval([]))
  r = subprocess.run(["python3", "eval.py"], cwd=tmp_path, capture_output=True, text=True,
                     env={"OUT_DIR": str(tmp_path / "out"), "PATH": "/usr/bin:/bin"})
  res = json.loads(r.stdout)
  c = next(c for c in res["checks"] if c["name"] == "check_P2_01_rows")
  assert c["score"] == 0.75 and c["ok"] is False


def test_specbook_dependency_rule_roots_rank_highest():
  b = specbook.SpecBook()
  b.add(1, "deliverable", "/out/report.xlsx")
  b.add(3, "input", "power curve in kW")                                     # 2
  _, conv = b.add(2, "method", "kW x h -> MWh", depends_on="2")              # 3
  _, energy = b.add(1, "value", "annual_energy_mwh", depends_on="3")          # 4
  b.add(2, "value", "revenue_eur", depends_on=[4])                            # 5
  assert [it["id"] for it in b.items] == [1, 2, 3, 4, 5]  # roots first within P1
  assert b.get(2)["importance"] == 1 and conv["importance"] == 1
  assert energy["raised"] == [(3, 2, 1), (2, 2, 1)]  # conversion and input raised to P1
  assert b.rank(2, 3) == ([], "kept at P1: items [3, 4, 5] depend on it")
  assert b.link(2, "5") == (None, "depends_on [5] would make a cycle with item 2")
  assert b.add(2, "value", "x", depends_on="99")[0] is None
  assert "4. [P1] #4 (value) annual_energy_mwh (needs #3)" in b.render()
  assert b.p1_tops() == [4]  # the input and conversion are P1 only through the energy value


def test_specbook_problems_and_force_rank():
  b = specbook.SpecBook()
  b.add(1, "deliverable", "/out/a.json")
  for t in "abcde":
    b.add(1, "requirement", f"req {t}")
  b.add(1, "assumption", "dims are metres")
  probs = b.problems()
  assert any("P1 on their own" in p for p in probs) and any("no P2 or P3" in p for p in probs)
  assert any("no value item" in p for p in probs)
  demoted = b.force_rank()
  assert demoted and len(b.p1_tops()) <= int(0.4 * 6)
  assert b.get(7)["importance"] == 3 and b.get(1)["importance"] == 1
  assert b.problems() == ["no value item: add one per key numeric result (snake_case name, unit, "
                          "how it is obtained) with spec_add kind=value"]
  assert specbook.check_item("tests/check_P2_04_i7_area.py") == 7
