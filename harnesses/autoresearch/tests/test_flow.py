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


HARNESS_MODULES = ("serve", "agent", "survey", "condense", "stuck", "calc_runner", "prompts",
                   "workspace")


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
    self.survey_prompts = []
    self.gate_errors = []

  async def create(self, **kw):
    msgs = kw["messages"]
    system = msgs[0]["content"]
    done = sum(m["role"] == "tool" for m in msgs)
    if not kw.get("tools") and msgs[0]["role"] == "user":  # survey: one file or a merge
      self.survey_prompts.append(msgs[0]["content"])
      return reply("summary of the file; " * 40)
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
          "evidence": {"R1": [{"file": "answer.txt", "quote": "force_kN="}],
                       "R2": [{"file": "answer.txt", "quote": "force_kN"}]},
          "insights": {i: "keep" for i in ids}, "feedback": f"fix more ({s})"}) + "\n```")
    # researcher: fixed order read_summaries -> write_decisions -> work
    seen = " ".join(m.get("content", "") for m in msgs if m["role"] == "tool")
    if "# File summaries" not in seen:
      self.iteration += 1
      early = [("read_file", {"path": f"{self.workdir}/input.txt"})] if self.iteration == 1 else []
      return reply(None, early + [("read_summaries", {})])  # the early read is refused
    if "decisions D" not in seen:
      self.gate_errors.append(seen)
      return reply(None, [("bash", {"command": "ls"}),  # refused: decisions first
                          ("write_decisions", {"text": f"work on R1; open input.txt; it{self.iteration}"})])
    if f"bytes to {self.rd}/calculations.md" not in seen:
      q = {1: 1.0, 2: 9.0, 3: 2.0}[self.iteration]
      extra = [("write_file", {"path": f"{self.workdir}/out/junk_{self.iteration}.txt",
                               "content": "tmp"})] if self.iteration == 2 else []
      return reply(None, [("write_file", {"path": f"{self.rd}/calculations.md",
                                          "content": CALCS.format(q=q)})] + extra)
    if "calculations ok" not in seen:
      return reply(None, [("run_calculations", {})])
    if "added I" not in seen:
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
               "AR_MAX_ITERS": "3", "AR_RUBRIC_SEC": "30",
               "AR_FINALIZE_MIN_SEC": "20"}.items():  # 130 s iterations: finalize = last 26 s
    monkeypatch.setenv(k, v)
  for m in HARNESS_MODULES:  # fresh imports, all sharing the scripted `agent`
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
  return ar, session, work, rd, msg, script


def test_loop_keeps_better_discards_worse(run):
  ar, session, work, rd, msg, script = run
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
  assert {"summaries", "decisions", "inspect", "edit", "execute", "insight"} >= {
      e["step"] for e in events if e["event"] == "step"}
  assert ar.ledger.total() > 0
  # survey: every project file has a summary smaller than the file
  summaries = (rd / "summaries.md").read_text()
  assert f"## {work}/input.txt\n9 bytes" in summaries
  block = summaries.split(f"## {work}/input.txt\n")[1].split("\n## ")[0]
  assert len(block.splitlines()[1]) < 9
  assert "summary failed" not in summaries and script.survey_prompts
  # gate: summaries first (the early read_file was refused), then decisions, then the rest
  refused = [(e["tool"], e["gate"]) for e in events if e["event"] == "gate_refused"]
  assert refused[0] == ("read_file", "summaries")
  assert ("bash", "decisions") in refused and len(refused) == 4  # 1 + one bash per iteration
  assert all(f"### D{k} · decisions of iteration {k}" in log for k in (1, 2, 3))
  assert log.index("### D1") < log.index("### I1")
  assert any(e["event"] == "survey_end" and e["summarized"] == 1 for e in events)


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


def test_inspect_cap_and_finalize(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.syspath_prepend(str(HERE))
  sys.modules.pop("serve", None)
  import serve
  ar = serve.AutoResearch(FakeSession(tmp_path, "task"))
  ar.expected = [str(tmp_path / "out" / "report.md"), str(tmp_path / "out" / "pkg.zip")]
  ar.iter_seconds, ar.iter_changes, ar.cap_sent, ar.finalizing = 600, 0, set(), False
  ar.iter_start = time.monotonic() - 60  # 10 %: no note yet
  assert ar.inspect_cap() == ""
  ar.iter_start = time.monotonic() - 160  # 27 %
  assert "25% of this iteration" in ar.inspect_cap()
  # finalize length: 5 min minimum, 20 % above 25 min, never longer than the iteration
  assert [ar.finalize_sec(s) for s in (200, 600, 1500, 3000)] == [200, 300, 300, 600]
  assert ar.inspect_cap() == ""  # once per threshold

  async def flow():
    ar.iter_start = time.monotonic() - 250  # 5.8 min left of 10: not finalizing yet
    r = await ar.research_tool("read_file", {"path": str(tmp_path / "x")})
    assert "FINALIZE" not in r
    ar.iter_start = time.monotonic() - 310  # 4.8 min left: inside the 5 min minimum
    r = await ar.research_tool("bash", {"command": "true"})
    assert "FINALIZE" in r and "report.md" in r and "pkg.zip" in r
    assert ar.finalizing
    assert "no more reading" in await ar.research_tool("read_file", {"path": str(tmp_path / "x")})
    await ar.placeholders()  # nothing was written: the loop writes placeholders
    assert await ar.missing() == []

  asyncio.run(flow())
  import zipfile
  assert "Placeholder" in (tmp_path / "out" / "report.md").read_text()
  assert zipfile.ZipFile(tmp_path / "out" / "pkg.zip").namelist() == ["README.txt"]


def test_short_task_still_gets_an_iteration(tmp_path, monkeypatch):
  """The kit's smoke task has 600 s: with default phase budgets research must still run."""
  work = tmp_path / "project"
  (work / "out").mkdir(parents=True)
  rd = tmp_path / "rd"
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_RESEARCH_DIR", str(rd))
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.setenv("AR_MAX_ITERS", "1")
  for m in HARNESS_MODULES:  # fresh imports, all sharing the scripted `agent`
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


def test_gate_order_and_finalize_opens_it(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.setenv("AR_RESEARCH_DIR", str(tmp_path / "rd"))
  for m in HARNESS_MODULES:
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import serve
  ar = serve.AutoResearch(FakeSession(tmp_path, "task"))
  ar.summaries = "# File summaries\n## /p/a.pdf\n10 bytes\nx"
  ar.iter_start, ar.iter_seconds, ar.finalizing = time.monotonic(), 900, False
  ar.gate, ar.context["iteration"] = "summaries", 1

  async def flow():
    assert "read_summaries" in await ar.research_tool("bash", {"command": "ls"})
    assert "read_summaries" in await ar.research_tool("write_decisions", {"text": "x"})
    assert "/p/a.pdf" in await ar.research_tool("read_summaries", {})
    assert "write_decisions" in await ar.research_tool("read_file", {"path": "/p/a.pdf"})
    assert "write_decisions" in await ar.research_tool("write_file", {"path": "/x", "content": ""})
    assert ar.iter_changes == 0  # refused edits are no changes
    assert "all tools are available" in await ar.research_tool("write_decisions", {"text": "plan"})
    assert "exit code 0" in await ar.research_tool("bash", {"command": "true"})
    # a new iteration that never got past the summaries: the finalize step opens the gate
    ar.gate, ar.iter_start = "summaries", time.monotonic() - 700  # 3.3 min of 15 left
    assert "exit code 0" in await ar.research_tool("bash", {"command": "true"})

  asyncio.run(flow())
  assert "### D1 · decisions of iteration 1" in ar.results_log and "plan" in ar.results_log


def test_relative_research_paths_and_file_access(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.setenv("AR_RESEARCH_DIR", str(tmp_path / "rd"))
  for m in HARNESS_MODULES:
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import access
  import serve
  work = tmp_path / "proj"
  (work / "specs").mkdir(parents=True)
  (work / "specs" / "wind.txt").write_text("V = 115 mph")
  ar = serve.AutoResearch(FakeSession(work, "task"))
  rd = tmp_path / "rd"
  (rd / "lib").mkdir(parents=True)
  ar.access = access.Access(str(work), str(rd), {str(work / "specs" / "wind.txt")})
  ar.iter_start, ar.iter_seconds, ar.finalizing = time.monotonic(), 900, False
  ar.gate, ar.context["iteration"] = "open", 1
  assert ar.resolve("calculations.md") == f"{rd}/calculations.md"
  assert ar.resolve("lib/geo.py") == f"{rd}/lib/geo.py"
  assert ar.resolve("output/a.txt") == f"{work}/output/a.txt"

  async def flow():
    await ar.research_tool("write_file", {"path": "calculations.md", "content": "## C1: a\n"})
    assert (rd / "calculations.md").exists() and not (work / "calculations.md").exists()
    assert "refused" in await ar.research_tool("write_file", {"path": "solve.py", "content": ""})
    assert "wrote" in await ar.research_tool("write_file", {"path": "lib/geo.py", "content": "X=1"})
    assert "refused" in await ar.research_tool("read_file", {"path": "specs/wind.txt"})
    assert "refused" in await ar.research_tool("bash", {"command": "ls -R"})
    out = await ar.research_tool("write_decisions", {"text": "open wind.txt for the speed"})
    assert "wind.txt" in out
    assert "115 mph" in await ar.research_tool("read_file", {"path": "specs/wind.txt"})

  asyncio.run(flow())


def test_checks_are_recomputed_by_code(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("AR_WORK_ROOT", str(tmp_path / "wsroot"))
  monkeypatch.setenv("AR_RESEARCH_DIR", str(tmp_path / "rd"))
  for m in HARNESS_MODULES:
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import serve
  work = tmp_path / "proj"
  (work / "output").mkdir(parents=True)
  (work / "output" / "drift.txt").write_text("0.61")
  ar = serve.AutoResearch(FakeSession(work, "task"))
  (tmp_path / "rd").mkdir()
  (tmp_path / "rd" / "calc_runner.py").write_bytes((HERE / "calc_runner.py").read_bytes())
  ar.rubric = [{"id": f"R{n}", "weight": 3, "kind": "check", "text": "x"} for n in range(1, 6)]
  read = 'd = float(open(WORKDIR + "/output/drift.txt").read())\n'
  raw = {"R1": {"code": read + 'result = {"value": d, "limit": 0.55, "sense": "<="}'},
         "R2": {"code": read + 'result = {"value": d, "limit": 0.75, "sense": "<="}'},
         "R3": {"code": "1/0"},
         "R4": {"value": "0.4", "pass": True}}  # a claimed pass without code
  out = asyncio.run(ar.run_checks(raw))
  assert out["R1"]["pass"] is False and out["R1"]["margin"] == pytest.approx(-0.1091, abs=1e-3)
  assert out["R2"]["pass"] is True
  assert out["R3"]["pass"] is False and "ZeroDivisionError" in out["R3"]["error"]
  assert out["R4"]["pass"] is False and out["R5"]["pass"] is False

  # write_check: saved as checks/<id>.py, run at once, used by later evaluations over the JSON
  async def tool():
    msg = await ar.write_check("R5", read + 'result = {"value": d, "limit": 0.6, "sense": ">="}')
    assert "PASS" in msg and "margin +0.017" in msg
    assert "FAILED to run" in await ar.write_check("R3", "x = undefined_name")
    assert "not a check item" in await ar.write_check("R9", "result = {}")
    out = await ar.run_checks({"R5": {"code": "1/0"}})  # the saved file wins over JSON code
    assert out["R5"]["pass"] is True and "ZeroDivisionError" not in str(out["R5"])
    assert "### R5" in await ar.saved_check_code()
    assert await ar.missing_checks() == ["R1", "R2", "R4"]  # R3 and R5 saved via write_check
  asyncio.run(tool())
  assert (tmp_path / "rd" / "checks" / "R5.py").exists()
