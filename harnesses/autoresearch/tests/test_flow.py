"""Offline end-to-end test: a fake task session (local folders) and a scripted model.

Run: uv run --with openai --with websockets --with pytest python -m pytest harnesses/autoresearch/tests -q
"""

import asyncio
import json
import os
import pathlib
import subprocess
import sys
import time
import types

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))  # first: this harness's serve.py, not the root one
sys.path.insert(1, str(HERE.parent.parent))  # repository root: taskbridge.py


class FakeSession:
  def __init__(self, workdir, instruction, limit=3600):
    self.workdir = str(workdir)
    self.instruction = instruction
    self.final_message = ""
    self.deadline = time.monotonic() + limit
    self.logs, self.usages = [], []

  def time_left(self):
    return self.deadline - time.monotonic()

  async def exec(self, command, timeout_sec=120):
    r = subprocess.run(["bash", "-c", command], cwd=self.workdir, capture_output=True, text=True,
                       timeout=timeout_sec)
    return {"exit_code": r.returncode, "output": r.stdout + r.stderr}

  async def read_file(self, path):
    import taskbridge
    try:
      return pathlib.Path(path).read_bytes()
    except OSError as exc:
      raise taskbridge.TaskError(str(exc)) from exc

  async def write_file(self, path, data, append=False):
    p = pathlib.Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = data.encode() if isinstance(data, str) else data
    p.write_bytes(data)
    return len(data)

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, *a):
    self.usages.append(a)


def reply(content=None, calls=()):
  tool_calls = [{"id": f"c{n}", "type": "function",
                 "function": {"name": name, "arguments": json.dumps(args)}}
                for n, (name, args) in enumerate(calls)]
  msg = types.SimpleNamespace(content=content, tool_calls=tool_calls or None)
  msg.model_dump = lambda exclude_none=True: {
      "role": "assistant", **({"content": content} if content else {}),
      **({"tool_calls": json.loads(json.dumps(tool_calls))} if tool_calls else {})}
  usage = types.SimpleNamespace(prompt_tokens=1000, completion_tokens=200,
                                prompt_tokens_details=types.SimpleNamespace(cached_tokens=0))
  return types.SimpleNamespace(usage=usage, choices=[types.SimpleNamespace(
      message=msg, finish_reason="stop")])


CALCS = """# Calculations

## C1: Load
depends: -
Area load from the task.
```python
result = {{"q_kpa": {q}}}
```

## C2: Force
depends: C1
Force on 10 m2.
```python
f = R["C1"]["q_kpa"] * 10
open(WORKDIR + "/out/answer.txt", "w").write(f"force_kN={{f}}\\n")
result = {{"f_kn": f}}
```
"""


class Script:
  """Scripted model. Evaluator scores per iteration: 0.5 keep, 0.3 discard, 0.8 keep."""

  def __init__(self, workdir, rd):
    self.workdir, self.rd = workdir, rd
    self.iteration = 0
    self.eval_scores = [0.5, 0.3, 0.8]

  async def create(self, **kw):
    msgs = kw["messages"]
    system = msgs[0]["content"]
    done = sum(m["role"] == "tool" for m in msgs)
    if kw.get("tool_choice") == "none":
      return reply("wrap-up summary")
    if system.startswith("You write the validation set"):
      return reply(json.dumps({"items": [
          {"id": "R1", "weight": 3, "kind": "deliverable", "text": "out/answer.txt exists"},
          {"id": "R2", "weight": 1, "kind": "value", "text": "force correct"}]}))
    if system.startswith("You are an independent reviewer"):
      s = self.eval_scores[self.iteration - 1]
      ids = sorted(set(__import__("re").findall(r"### (I\d+) ", msgs[1]["content"])))
      return reply("```json\n" + json.dumps({
          "scores": {"R1": s, "R2": s}, "notes": {"R2": "check unit"},
          "insights": {i: "keep" for i in ids}, "feedback": f"fix more ({s})"}) + "\n```")
    # researcher
    if done == 0:
      self.iteration += 1
      q = {1: 1.0, 2: 9.0, 3: 2.0}[self.iteration]
      extra = [("write_file", {"path": f"{self.workdir}/out/junk_{self.iteration}.txt",
                               "content": "tmp"})] if self.iteration == 2 else []
      return reply(None, [("write_file", {"path": f"{self.rd}/calculations.md",
                                          "content": CALCS.format(q=q)})] + extra)
    if done in (1, 2) and not any("calculations ok" in m.get("content", "") for m in msgs
                                  if m["role"] == "tool"):
      return reply(None, [("run_calculations", {})])
    if not any("added I" in m.get("content", "") for m in msgs if m["role"] == "tool"):
      return reply(None, [("add_insight", {"text": f"force computed it{self.iteration}",
                                           "refs": "C1, C2"}),
                          ("write_file", {"path": f"{self.rd}/results.md", "content": "hack"})])
    return reply("done for this iteration")


@pytest.fixture()
def run(tmp_path, monkeypatch):
  work = tmp_path / "project"
  (work / "out").mkdir(parents=True)
  (work / "input.txt").write_text("q = given")
  rd = tmp_path / "rd"
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  for k, v in {"AR_RESEARCH_DIR": str(rd), "AR_WORK_ROOT": str(tmp_path / "wsroot"),
               "AR_START_SEC": "130", "AR_EVAL_SEC": "10", "AR_RESERVE_SEC": "0",
               "AR_MAX_ITERS": "3", "AR_RUBRIC_SEC": "30"}.items():
    monkeypatch.setenv(k, v)
  for m in ("serve", "agent"):
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))  # pytest puts the repository root (root serve.py) first
  import agent
  import serve
  script = Script(str(work), str(rd))
  agent._client = types.SimpleNamespace(chat=types.SimpleNamespace(
      completions=types.SimpleNamespace(create=script.create)))
  session = FakeSession(work, f"Compute the force and write it to {work}/out/answer.txt.")
  ar = serve.AutoResearch(session)
  msg = asyncio.run(ar.solve())
  return ar, session, work, rd, msg


def test_loop_keeps_better_discards_worse(run):
  ar, session, work, rd, msg = run
  events = [json.loads(l) for l in ar.metrics.read_text().splitlines()]
  evals = [e for e in events if e["event"] == "eval"]
  assert [(e["iteration"], e["kept"]) for e in evals] == [(1, True), (2, False), (3, True)]
  assert evals[-1]["best"] == pytest.approx(0.8)
  # best state (iteration 3: q=2) is in place, the discarded junk file is gone
  assert (work / "out" / "answer.txt").read_text() == "force_kN=20.0\n"
  assert not (work / "out" / "junk_2.txt").exists()
  assert "q_kpa\": 2.0" in (rd / "calculations.md").read_text()
  # results.md is append-only: every insight and verdict survives, the overwrite was undone
  log = (rd / "results.md").read_text()
  assert "hack" not in log.splitlines()[0]
  for s in ("### I1 ", "### I2 ", "### I3 ", "→ KEPT", "→ DISCARDED", "refs C1, C2"):
    assert s in log
  assert log.index("### E1") < log.index("### I2") < log.index("### E2")
  # budget grows by 50 % after the non-improving iteration 2
  budgets = [e for e in events if e["event"] == "budget_increase"]
  assert len(budgets) == 1 and budgets[0]["next_sec"] == 195
  # git: main holds the best state, every attempt has a ref
  assert ar.ws.out("for-each-ref", "--format=%(refname)", "refs/attempts/").split() == [
      "refs/attempts/1", "refs/attempts/2", "refs/attempts/3"]
  assert b"2.0" in ar.ws.read("calculations.md", "best")
  assert "out/answer.txt" in msg and "0.800" in msg
  assert {"inspect", "edit", "execute", "insight"} >= {e["step"] for e in events if e["event"] == "step"}
  assert ar.ledger.total() > 0


def test_runner_dependencies():
  import calc_runner
  text = """## C1: a
depends: -
```python
result = {"a": 2}
```
## C2: b
depends: C1
```python
result = {"b": R["C1"]["a"] * 3}
```
## C3: undeclared
depends: -
```python
result = {"c": R["C1"]["a"]}
```
## C4: after failure
depends: C3
```python
result = {"d": 1}
```
## C5: cycle
depends: C6
```python
result = {}
```
## C6: cycle
depends: C5
```python
result = {}
```
"""
  data = calc_runner.run(text, "/tmp")
  c = data["calcs"]
  assert c["C2"]["result"] == {"b": 6}
  assert c["C3"]["status"] == "error" and "depends line of C3" in c["C3"]["error"]
  assert c["C4"]["status"] == "skipped"
  assert any("cycle" in p for p in data["problems"])


def test_inspect_cap_and_project_map(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.syspath_prepend(str(HERE))
  sys.modules.pop("serve", None)
  import serve
  ar = serve.AutoResearch(FakeSession(tmp_path, "task"))
  ar.iter_seconds, ar.iter_changes, ar.cap_sent = 600, 0, set()
  ar.iter_start = time.monotonic() - 60  # 10 %: no note yet
  assert ar.inspect_cap() == ""
  ar.iter_start = time.monotonic() - 160  # 27 %
  note = ar.inspect_cap()
  assert "25% of this iteration" in note and "Record the project map" in note
  assert ar.inspect_cap() == ""  # once per threshold
  ar.results_log += "\n\n### I1 · iteration 1 · t=3 min · refs -\nProject map: plans in /w/a.pdf\n"
  assert ar.project_map() == "Project map: plans in /w/a.pdf"
  ar.iter_start = time.monotonic() - 320  # 53 %
  note = ar.inspect_cap()
  assert "50% of this iteration" in note and "Record the project map" not in note
  ar.cap_sent, ar.iter_changes = set(), 1  # after an edit: no notes
  assert ar.inspect_cap() == ""


def test_short_task_still_gets_an_iteration(tmp_path, monkeypatch):
  """The kit's smoke task has 600 s: with default phase budgets research must still run."""
  work = tmp_path / "project"
  (work / "out").mkdir(parents=True)
  rd = tmp_path / "rd"
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_RESEARCH_DIR", str(rd))
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.setenv("AR_MAX_ITERS", "1")
  for m in ("serve", "agent"):
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import agent
  import serve
  script = Script(str(work), str(rd))
  agent._client = types.SimpleNamespace(chat=types.SimpleNamespace(
      completions=types.SimpleNamespace(create=script.create)))
  session = FakeSession(work, f"Write the force to {work}/out/answer.txt.", limit=600)
  ar = serve.AutoResearch(session)
  assert (ar.rubric_sec, ar.eval_sec, ar.reserve_sec) == pytest.approx((60, 90, 30), abs=1)
  asyncio.run(ar.solve())
  events = [json.loads(l) for l in ar.metrics.read_text().splitlines()]
  budget = next(e for e in events if e["event"] == "budget")
  assert budget["budget_sec"] >= 400
  assert [e["iteration"] for e in events if e["event"] == "eval"] == [1]
  assert (work / "out" / "answer.txt").exists()
