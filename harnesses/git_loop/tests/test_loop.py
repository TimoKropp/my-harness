"""The whole loop offline: fake task container, scripted model."""

import asyncio
import json
import pathlib
import subprocess

from harnesses.git_loop import config
from harnesses.git_loop.controller import GitLoop
from harnesses.git_loop.metrics import read_jsonl

from .conftest import FakeSession, call, reply


def run_py(target, area, extra=""):
  return (f"import json, os, pathlib\n{extra}\n"
          f"p = pathlib.Path(os.environ['OUT_DIR'] + {target!r})\n"
          "p.parent.mkdir(parents=True, exist_ok=True)\n"
          f"p.write_text(json.dumps({{'area': {area}}}))\n")


EVAL_PY = """import json, os, pathlib
target = {target!r}
out = pathlib.Path(os.environ["OUT_DIR"] + target)
checks, values = [], {{}}
try:
  w, h = map(float, pathlib.Path(os.environ["PROJECT_DIR"], "dims.txt").read_text().split())
  area = json.loads(out.read_text())["area"]
  values["area"] = area
  checks.append({{"name": "area", "ok": abs(area - w * h) < 1e-9, "detail": str(area)}})
except Exception as e:
  checks.append({{"name": "read", "ok": False, "detail": str(e)}})
print(json.dumps({{"gate": all(c["ok"] for c in checks), "checks": checks, "values": values}}))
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
      if step == 0:
        return reply(None, [call("ws_write", path="spec.md", content=(
            f"```deliverables\n{target}\n```\n## Key values\n- area (m2)\n"))])
      return reply("spec written")
    if role == "spec_review":
      return reply("APPROVE")
    if role == "eval":
      steps = [call("ws_write", path="eval.py", content=EVAL_PY.format(target=target)),
               call("try_eval")]
      return reply(None, [steps[step]]) if step < len(steps) else reply("eval written")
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


def test_full_loop(tmp_path, env, fake_model):
  sess, target = make_session(tmp_path)
  fm = fake_model(full_script(target))
  loop = GitLoop(sess, make_cfg(tmp_path), env)
  final = asyncio.run(loop.solve())
  assert final == "refined: area 12"
  # the deliverable of the best state is published
  assert json.loads(pathlib.Path(target).read_text()) == {"area": 12}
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
  assert {(e["role"], e["path"]) for e in denied} == {("worker", "eval.py"), ("critic", "solution/run.py")}
  cands = {e["label"]: e for e in ev if e["event"] == "candidate"}
  assert cands["i1c0"]["decision"] == "accepted" and cands["i1c1"]["decision"] == "discarded"
  assert cands["i1c1"]["score"]["gate"] == 0
  assert cands["i2c0"]["decision"] == "invalid"
  assert cands["i2c1"]["key"] == [1, 1.0, 0.5, 6.0, 1.0] and cands["i2c1"]["decision"] == "discarded"
  assert cands["r1c0"]["decision"] == "accepted" and cands["r1c0"]["key"] == [1, 1.0, 0.5, 8.0, 1.0]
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
  # the default gate only checks that the file exists: the (wrong) answer is delivered
  assert json.loads(pathlib.Path(target).read_text()) == {"area": 13}
  assert [c[0] for c in fm.calls] == ["worker", "worker"]
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  assert [e["event"] for e in ev if e["event"] in ("spec_fallback", "candidate", "publish")] == [
      "spec_fallback", "candidate", "publish"]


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
  assert json.loads(pathlib.Path(target).read_text()) == {"area": 12}
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  assert any(e["event"] == "error" and "boom" in e["error"] for e in ev)
  assert any(e["event"] == "bundle" for e in ev)


def test_constant_false_eval_falls_back_to_default_gate(tmp_path, env, fake_model):
  """An eval.py that always prints gate false is rejected; the default gate is used."""
  sess, target = make_session(tmp_path)
  base = full_script(target)
  constant = "print('{\"gate\": false, \"checks\": [], \"values\": {}}')"

  def script(role, label, step, msgs):
    if role == "eval":
      return reply(None, [call("ws_write", path="eval.py", content=constant)]) if step == 0 \
          else reply("done")
    return base(role, label, step, msgs)

  fake_model(script)
  cfg = make_cfg(tmp_path, max_iterations=1, refine_rounds=0)
  cfg["components"].update(critic=False, judge=False)
  loop = GitLoop(sess, cfg, env)
  asyncio.run(loop.solve())
  ev = read_jsonl(loop.ws.base / "metrics.jsonl")
  fb = [e for e in ev if e["event"] == "eval_fallback"]
  assert fb and "OUT_DIR" in fb[0]["reason"]
  assert "DELIVERABLES" in (loop.ws.path / "eval.py").read_text()
  # with the default gate the correct candidate passes
  assert next(e for e in ev if e["event"] == "candidate" and e["label"] == "i1c0")["key"][0] == 1
