"""The whole loop offline: fake task container, scripted model."""

import asyncio
import json
import pathlib
import re

import pytest
import subprocess

from harnesses.git_loop import config
from harnesses.git_loop.controller import GitLoop
from harnesses.git_loop.metrics import read_jsonl

from .conftest import FakeSession, call, reply


def run_py(target, area, extra=""):
  return (f"import json, os, pathlib\n{extra}\n"
          f"p = pathlib.Path(os.environ['OUT_DIR'] + {target!r})\n"
          "p.parent.mkdir(parents=True, exist_ok=True)\n"
          f"p.write_text(json.dumps({{'area': {area}, 'note': 'rectangle area from dims.txt, width x height'}}))\n")


CHECK_AREA = """import json, os, pathlib, sys
target = {target!r}
w, h = map(float, pathlib.Path(os.environ["PROJECT_DIR"], "dims.txt").read_text().split())
try:
  area = json.loads(pathlib.Path(os.environ["OUT_DIR"] + target).read_text())["area"]
except Exception as e:
  sys.exit(f"no area: {{e}}")
print(f"VALUE area {{area}}")
sys.exit(0 if abs(area - w * h) < 1e-9 else f"area {{area}} != {{w * h}}")
"""


def make_session(tmp_path):
  s = FakeSession(tmp_path, "")
  (pathlib.Path(s.workdir) / "dims.txt").write_text("3 4")
  target = f"{s.workdir}/output/result.json"
  s.instruction = f"Compute the area of the rectangle in dims.txt and write {target} with key area."
  return s, target


def make_cfg(tmp_path, **over):
  cfg = config.load({})
  cfg.update({"task_tmp": str(tmp_path / "taskbox"), "max_iterations": 2, "workers": 2,
              "refine_rounds": 1, **over})
  return cfg


def full_script(target):
  def script(role, label, step, msgs):
    if role == "spec":
      steps = [call("spec_add", importance=3, kind="assumption", text="dims.txt holds width and height"),
               call("spec_add", importance=1, kind="requirement", text="area = width * height"),
               call("spec_add", importance=2, kind="value", text="area in m2", depends_on="3"),
               call("ws_write", path="spec.md", content="overwrite")]
      return reply(None, [steps[step]]) if step < len(steps) else reply("spec written")
    if role == "spec_review":
      return reply("APPROVE")
    if role == "eval" and "These value items have no check" in msgs[1]["content"]:
      steps = [call("add_check", item=4, name="area value", code=CHECK_AREA.format(target=target))]
      return reply(None, [steps[step]]) if step < len(steps) else reply("value checks written")
    if role == "eval":
      steps = [call("add_check", item=3, name="area matches dims", code=CHECK_AREA.format(target=target)),
               call("add_check", item=4, name="broken", code="def ("),
               call("try_eval")]
      return reply(None, [steps[step]]) if step < len(steps) else reply("checks written")
    if role == "worker":
      plan = {
          "i1c0": [call("ws_write", path="eval.py", content="print('{\"gate\": true}')"),
                   call("ws_write", path="solution/run.py", content=run_py(target, "3*4")),
                   call("run_candidate")],
          "i1c1": [call("ws_write", path="solution/run.py", content=run_py(target, 13))],
          "i2c0": None,  # no change, no summary -> invalid
          "i2c1": [call("ws_write", path="solution/run.py", content=run_py(target, "12", "# v2"))],
      }[label]
      if plan is None:
        return reply("")
      return reply(None, [plan[step]]) if step < len(plan) else reply(f"{label}: area written")
    if role == "refiner":
      if step == 0:
        return reply(None, [call("ws_write", path="solution/run.py",
                                 content=run_py(target, "3*4", "# refined"))])
      return reply("refined: area 12")
    if role == "critic":
      steps = [call("ws_write", path="attacks/a2_1.py", content="import sys; sys.exit(0)"),
               call("ws_write", path="attacks/a2_2.py", content="print('always fails'); raise SystemExit(1)"),
               call("ws_write", path="solution/run.py", content="cheat")]
      return reply(None, [steps[step]]) if step < len(steps) else reply("two attacks")
    if role == "judge":
      return reply(json.dumps({"score": {"r1c0": 8}.get(label, 6), "reasons": "ok"}))
    raise AssertionError(role)
  return script


PARTS = ("gate", "agreement", "survived", "judge", "checks")


@pytest.mark.parametrize("mode", ["weighted", "lexicographic"])
def test_full_loop(tmp_path, env, fake_model, mode):
  sess, target = make_session(tmp_path)
  fm = fake_model(full_script(target))
  cfg = make_cfg(tmp_path)
  cfg["score"] = {**cfg["score"], "mode": mode}
  loop = GitLoop(sess, cfg, env)
  final = asyncio.run(loop.solve())
  assert final == "refined: area 12"
  # the deliverable of the best state is published
  assert json.loads(pathlib.Path(target).read_text())["area"] == 12
  ws = loop.ws
  log = ws.out("log", "--format=%s", "main").splitlines()
  assert log[-3:] == ["eval", "spec", "init: task"]
  assert "worker: i1c0" in log and "refiner: r1c0" in log and "critic: iteration 2" in log
  assert ws.out("tag") == "eval/v1"
  attempts = ws.out("for-each-ref", "--format=%(refname)", "refs/attempts").splitlines()
  assert len(attempts) == 2  # i1c1 (gate fails) and i2c1 (not better); i2c0 made no commit
  # eval.py is unchanged since the eval tag on main
  assert ws.unchanged("eval/v1", "main", ["task.md", "spec.md", "eval.py"])
  ev = read_jsonl(ws.base / "metrics.jsonl")
  denied = [e for e in ev if e["event"] == "permission_denied"]
  assert {(e["role"], e["path"]) for e in denied} == {
      ("worker", "eval.py"), ("critic", "solution/run.py"), ("spec", "spec.md")}
  # the spec is ranked: P1 before P2 before P3, whatever the order of spec_add calls
  spec = (ws.path / "spec.md").read_text()
  assert [(it["importance"], it["kind"]) for it in loop.book.items] == [
      (1, "deliverable"), (1, "requirement"), (2, "value"), (3, "assumption")]
  assert "[P2] #4 (value) area in m2 (needs #3)" in spec
  assert not any(e["event"].startswith("spec_rank") for e in ev)  # the list met the rank rules
  assert sorted(p.name for p in (ws.path / "tests").glob("*.py")) == [
      "check_P1_01_i3_area_matches_dims.py", "check_P2_02_i4_area_value.py"]
  assert any(e["event"] == "eval_missing_values" and e["items"] == [4] for e in ev)
  cands = {e["label"]: e for e in ev if e["event"] == "candidate"}
  assert cands["i1c0"]["decision"] == "accepted" and cands["i1c1"]["decision"] == "discarded"
  assert cands["i1c1"]["score"]["gate"] == 0
  assert cands["i2c0"]["decision"] == "invalid"
  parts = {k: [c["score"][p] for p in PARTS] for k, c in cands.items()}
  assert parts["i2c1"] == [1, 1.0, 0.5, 6.0, 1.0] and cands["i2c1"]["decision"] == "discarded"
  assert cands["r1c0"]["decision"] == "accepted" and parts["r1c0"] == [1, 1.0, 0.5, 8.0, 1.0]
  if mode == "lexicographic":
    assert cands["i2c1"]["key"] == parts["i2c1"]
  else:
    # progress = 0.35 checks + 0.2 agreement + 0.15 survived + 0.3 judge/10
    assert cands["i2c1"]["key"] == [1, 0.805] and cands["r1c0"]["key"] == [1, 0.865]
  end = ev[-1]
  assert end["event"] == "run_end" and end["key"][0] == 1 and end["cost_total_usd"] > 0
  assert {"spec", "spec_review", "worker", "critic", "refiner", "judge"} <= set(end["tokens"])
  bundle = next(e for e in ev if e["event"] == "bundle")
  assert pathlib.Path(bundle["path"]).is_file() and bundle["log_chunks"] >= 1
  assert subprocess.run(["git", "bundle", "verify", bundle["path"]], capture_output=True).returncode == 0
  tsv = (ws.path / "results.tsv").read_text().splitlines()
  assert len(tsv) == 1 + 5
  assert {c[3] for c in fm.calls} == {"gemini-3.8-flash"}


def test_all_off_is_single_pass(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)

  def script(role, label, step, msgs):
    assert role == "worker", role
    if step == 0:
      return reply(None, [call("ws_write", path="solution/run.py", content=run_py(target, 13))])
    return reply("wrote it")

  fm = fake_model(script)
  cfg = make_cfg(tmp_path)
  cfg = config.deep_merge(cfg, config.all_off())
  loop = GitLoop(sess, cfg, env)
  assert asyncio.run(loop.solve()) == "wrote it"
  # without llm checks the built-in gate only checks the file: the (wrong) answer is delivered
  assert json.loads(pathlib.Path(target).read_text())["area"] == 13
  assert [c[0] for c in fm.calls] == ["worker", "worker"]
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  assert [e["event"] for e in ev if e["event"] in ("spec_fallback", "candidate", "publish")] == [
      "candidate", "publish"]
  assert next(e for e in ev if e["event"] == "candidate")["key"][0] == 1
  # the minimal spec (deliverable named in the task) exists without the Spec role
  assert "[P1] #1 (deliverable)" in (loop.ws.path / "spec.md").read_text()


def test_failure_keeps_published_main(tmp_path, env, fake_model):
  """An exception in a later phase still ends with main published and a bundle."""
  sess, target = make_session(tmp_path)
  base = full_script(target)

  def script(role, label, step, msgs):
    if role == "critic":
      raise RuntimeError("boom")
    return base(role, label, step, msgs)

  fake_model(script)
  loop = GitLoop(sess, make_cfg(tmp_path), env)
  asyncio.run(loop.solve())
  assert json.loads(pathlib.Path(target).read_text())["area"] == 12
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  assert any(e["event"] == "error" and "boom" in e["error"] for e in ev)
  assert any(e["event"] == "bundle" for e in ev)


def test_placeholder_output_fails_the_builtin_gate(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)

  def script(role, label, step, msgs):
    if step == 0:
      return reply(None, [call("ws_write", path="solution/run.py", content=(
          "import os, pathlib\n"
          f"p = pathlib.Path(os.environ['OUT_DIR'] + {target!r})\n"
          "p.parent.mkdir(parents=True, exist_ok=True)\np.write_text('dummy')\n"))])
    return reply("done")

  fake_model(script)
  loop = GitLoop(sess, config.deep_merge(make_cfg(tmp_path), config.all_off()), env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  cand = next(e for e in ev if e["event"] == "candidate")
  assert cand["key"][0] == 0 and cand["decision"] == "accepted"  # still beats "no solution"


def test_judge_veto_demotes_gate(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  base = full_script(target)

  def script(role, label, step, msgs):
    if role == "judge":
      return reply(json.dumps({"score": 0, "reasons": "placeholder content"}))
    return base(role, label, step, msgs)

  fake_model(script)
  cfg = make_cfg(tmp_path, max_iterations=1, refine_rounds=0)
  cfg["components"]["critic"] = False
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  c0 = next(e for e in ev if e["event"] == "candidate" and e["label"] == "i1c0")
  assert c0["key"][0] == 0 and "judge veto" in c0["reason"]
  assert any(e["event"] == "judge_veto" for e in ev)


def test_worker_nudge_and_spec_kept_on_timeout(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  base = full_script(target)
  seen = []

  def script(role, label, step, msgs):
    if role == "worker":
      if msgs[-1]["role"] == "tool" and "[controller:" in msgs[-1]["content"]:
        seen.append(step)
        if step < 20:
          return reply(None, [call("ws_write", path="solution/run.py", content=run_py(target, "3*4"))])
      if step < 14 and not seen:
        return reply(None, [call("bash", command="ls")])
      return reply("done")
    return base(role, label, step, msgs)

  fake_model(script)
  cfg = make_cfg(tmp_path, max_iterations=1, workers=1, refine_rounds=0, role_max_turns=2)
  cfg["components"].update(critic=False, judge=False)
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  assert seen and seen[0] == 12  # nudged after 12 calls without a solution/ write
  assert any(e["event"] == "nudge" and e["role"] == "worker" for e in ev)
  # the spec step ended after 2 turns, but the items it added are kept
  spec = (loop.ws.path / "spec.md").read_text()
  assert "(assumption) dims.txt" in spec and "[P1] #3 (requirement)" in spec


def critic_script(target, obey=True):
  base = full_script(target)

  def script(role, label, step, msgs):
    if role != "critic":
      return base(role, label, step, msgs)
    written = sum(1 for m in msgs if m["role"] == "tool" and m["content"].startswith("wrote"))
    if written >= 3:
      return reply("three attacks")
    if obey and msgs[-1]["role"] == "tool" and "[controller:" in msgs[-1]["content"]:
      m = re.search(r"attacks/(a\d+)_", msgs[0]["content"] + msgs[1]["content"])
      prefix = m.group(1) if m else label
      return reply(None, [call("ws_write", path=f"attacks/{prefix}_{written + 1}.py",
                               content="import sys; sys.exit(0)")])
    return reply(None, [call("ws_read", path="task.md")])
  return script


def test_critic_is_nudged_until_k_attacks(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  fake_model(critic_script(target))
  cfg = make_cfg(tmp_path, refine_rounds=0)
  cfg["components"]["judge"] = False
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  nudges = [e for e in ev if e["event"] == "nudge" and e["role"] == "critic"]
  # first nudge after 8 calls without an attack, then rolling after 5 calls per missing attack
  assert [(n["calls"], n["made"]) for n in nudges] == [(8, 0), (14, 1), (20, 2)]
  crit = next(e for e in ev if e["event"] == "critic")
  assert crit["attacks"] == ["a2_1.py", "a2_2.py", "a2_3.py"]
  assert not any(e["event"] == "critic_empty" for e in ev)


def test_critic_context_and_empty_critic(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  seen = {}
  base = critic_script(target, obey=False)

  def script(role, label, step, msgs):
    if role == "critic" and step == 0:
      seen["ctx"] = msgs[1]["content"]
    return base(role, label, step, msgs)

  fake_model(script)
  cfg = make_cfg(tmp_path, refine_rounds=0, role_max_turns=12)
  cfg["components"]["judge"] = False
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  assert "# Main's output files" in seen["ctx"] and "/output/result.json" in seen["ctx"]
  assert "(requirement) area = width * height" in seen["ctx"] and "check_P1_01_i3" in seen["ctx"]
  assert any(e["event"] == "critic_empty" for e in ev)
  # with 12 turns the remaining-turns rule fires before the turns run out
  left_rule = [e for e in ev if e["event"] == "nudge" and e["role"] == "critic" and e["calls"] >= 6]
  assert left_rule


def test_unparsed_judge_does_not_veto_and_judge_ignores_budget(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  base = full_script(target)

  def script(role, label, step, msgs):
    if role == "judge":
      return reply("")  # e.g. cut off: no verdict
    return base(role, label, step, msgs)

  fake_model(script)
  cfg = make_cfg(tmp_path, max_iterations=1, refine_rounds=0)
  cfg["components"]["critic"] = False
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  c0 = next(e for e in ev if e["event"] == "candidate" and e["label"] == "i1c0")
  assert c0["key"][0] == 1 and c0["score"]["judge"] == 0.0 and c0["decision"] == "accepted"
  assert not any(e["event"] == "judge_veto" for e in ev)
  assert any(e["event"] == "judge_unparsed" for e in ev)
  loop.cfg["budget_usd"] = 0.0
  assert loop.over_budget() and not loop.over_budget("judge")


def calc_script(target):
  base = full_script(target)

  def script(role, label, step, msgs):
    if role != "worker" or label != "i1c0":
      return base(role, label, step, msgs)
    plan = [call("unit_equation", equations="A = w*h", units="w = m; h = m", expected="area"),
            call("plausibility", equations="A = w*h", inputs="w = 3 m | 1 m | 10 m; h = 4 m",
                 expected="m^2 [1 .. 100]", claimed="12 m^2"),
            call("calc_table", table="w [m],h [m]\n3,4", formulas="A [m^2] = w*h",
                 save_as="solution/area.csv"),
            call("calc_table", table="w [m]\n3", formulas="A [m] = w", save_as="eval.py"),
            call("unit_check", value="12 m^2", to="cm^2"),
            call("ws_write", path="solution/run.py", content=run_py(target, "3*4")),
            call("run_candidate")]
    return reply(None, [plan[step]]) if step < len(plan) else reply("i1c0: area written")
  return script


def test_worker_calc_tools_and_try_events(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  fm = fake_model(calc_script(target))
  cfg = make_cfg(tmp_path, max_iterations=1, refine_rounds=0)
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  calc = [e for e in ev if e["event"] == "calc_tool"]
  assert [e["name"] for e in calc] == ["unit_equation", "plausibility", "calc_table", "calc_table",
                                       "unit_check"]
  assert not any(e["flagged"] or e["error"] for e in calc)
  # the saved table is part of the accepted candidate; the table aimed at eval.py was not saved
  assert "A [m^2]" in loop.ws.out("show", "main:solution/area.csv")
  assert loop.ws.unchanged("eval/v1", "main", ["eval.py"])
  tries = [e for e in ev if e["event"] == "try"]
  assert tries and tries[0]["gate"] is True and tries[0]["checks"] == 1.0 and tries[0]["p1"] == 1.0
  # value item #4 (area) was claimed as 12 m^2 in a clean plausibility call: verified
  assert tries[0]["verified"] == 1.0 and tries[0]["value_status"] == {"4": "verified"}
  cands = {e["label"]: e for e in ev if e["event"] == "candidate"}
  assert cands["i1c0"]["verified"] == 1.0
  assert cands["i1c1"]["verified"] == 0.0 and cands["i1c1"]["value_status"] == {"4": "unchecked"}


def test_calc_tools_switch_off(tmp_path, env):
  sess, _ = make_session(tmp_path)
  cfg = make_cfg(tmp_path)
  cfg["components"] = {**cfg["components"], "calc_tools": False}
  loop = GitLoop(sess, cfg, env)
  names = {t["function"]["name"] for t in loop.tools("worker", tmp_path, "x")[0]}
  assert "unit_equation" not in names and "run_candidate" in names
  on = GitLoop(sess, make_cfg(tmp_path), env)
  assert {"calc_table", "unit_check", "unit_equation", "plausibility"} <= {
      t["function"]["name"] for t in on.tools("worker", tmp_path, "x")[0]}
  assert "plausibility" not in {t["function"]["name"] for t in on.tools("judge", tmp_path, "x")[0]}


def rank_script(target, obey):
  """Spec role writes an unranked list (everything P1, value without dependency)."""
  base = full_script(target)

  def script(role, label, step, msgs):
    if role != "spec" or label == "eval" or label.startswith("evalvalues"):
      return base(role, label, step, msgs)
    if "breaks these rank rules" in msgs[1]["content"]:
      if not obey:
        return reply("left as is")
      fix = [call("spec_link", id=6, depends_on="2, 3"), call("spec_rank", id=4, importance=3),
             call("spec_rank", id=5, importance=2), call("spec_rank", id=7, importance=2)]
      return reply(None, [fix[step]]) if step < len(fix) else reply("ranked")
    adds = [call("spec_add", importance=1, kind="input", text="dims.txt: width and height in m"),
            call("spec_add", importance=1, kind="method", text="area = width * height", depends_on="2"),
            call("spec_add", importance=1, kind="requirement", text="result.json is valid JSON"),
            call("spec_add", importance=1, kind="requirement", text="area has unit m2"),
            call("spec_add", importance=1, kind="value", text="area [m2]"),
            call("spec_add", importance=1, kind="assumption", text="dims are metres")]
    return reply(None, [adds[step]]) if step < len(adds) else reply("spec written")
  return script


@pytest.mark.parametrize("obey", [True, False])
def test_spec_rank_rules_are_enforced(tmp_path, env, fake_model, obey):
  sess, target = make_session(tmp_path)
  fake_model(rank_script(target, obey))
  cfg = make_cfg(tmp_path, max_iterations=1, workers=1, refine_rounds=0)
  cfg["components"].update(critic=False, judge=False, spec_review=False)
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  probs = [e for e in ev if e["event"] == "spec_rank_problems"]
  assert probs and "P1 on their own" in " ".join(probs[0]["problems"])
  assert "value items [6] name no dependency" in " ".join(probs[0]["problems"])
  imp = {it["id"]: it["importance"] for it in loop.book.items}
  end = next(e for e in ev if e["event"] == "phase_end" and e["phase"] == "spec")
  assert imp[2] <= imp[3]  # the input stays at least as high as the method built on it
  if obey:
    assert len(probs) == 1 and end["forced"] == [] and end["rank_problems"] == []
    assert loop.book.problems() == []
    # once linked, the value's roots (input #2, method #3) rank at least as high as the value
    assert imp[2] <= imp[6] and imp[3] <= imp[6]
    assert imp == {1: 1, 2: 1, 3: 1, 4: 3, 5: 2, 6: 1, 7: 2}
  else:
    assert len(probs) == 2 and end["forced"] and end["rank_problems"]  # 2 re-prompts, then forced
    forced = next(e for e in ev if e["event"] == "spec_rank_forced")
    assert forced["left"] == ["value items [6] name no dependency: link each to the inputs, "
                              "conversions and intermediate values it is computed from (spec_link)"]
    assert imp[7] == 3  # the assumption nothing depends on goes to P3
  spec = (loop.ws.path / "spec.md").read_text()
  assert spec.index("#2 (input)") < spec.index("#3 (method)")  # roots first


def test_verification_statuses(tmp_path, env):
  sess, _ = make_session(tmp_path)
  loop = GitLoop(sess, make_cfg(tmp_path), env)
  loop.book.add(1, "input", "w, h in m")
  loop.book.add(1, "value", "area [m2]", depends_on="1")
  loop.book.add(2, "value", "perimeter [m]", depends_on="1")
  loop.book.add(3, "value", "diagonal [m]", depends_on="1")
  checks = [{"name": "check_P1_01_i2_area", "values": {"area": 12.0}},
            {"name": "check_P2_02_i3_perimeter", "values": {"perimeter": 14.0}}]
  loop.plaus["x"] = [{"claimed": "0.000012 km^2", "expected": "m^2 [1 .. 100]", "flagged": False},
                     {"claimed": "14 m", "expected": "m", "flagged": True}]
  rows, share = loop.verification("x", checks)
  assert [r["status"] for r in rows] == ["verified", "flagged", "no value"] and share == 1 / 3
  text = loop.verification_text(rows)
  assert "#3 perimeter [m] (perimeter = 14): flagged" in text and "#2" not in text
  assert "#4 diagonal [m] (no VALUE reported by its check): no value" in text
  assert loop.verification("other", checks)[1] == 0.0
