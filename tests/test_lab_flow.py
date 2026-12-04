"""End-to-end lab flow offline: fake task container (local bash), scripted model."""

import asyncio
import json
import pathlib
import subprocess
import time
import types

import pytest

import lab.agent as agent_mod
import lab.lab as lab_mod
import lab.tools as tools_mod


class FakeSession:
  def __init__(self, root):
    self.root = pathlib.Path(root)
    self.workdir = str(self.root / "work")
    self.task = {"session": "s1"}
    self.instruction = "Compute the roof live load in kN/m2 and write out/result.txt."
    self.final_message = ""
    self.logs, self.usages = [], []
    self.deadline = time.monotonic() + 3600

  def time_left(self):
    return self.deadline - time.monotonic()

  async def request(self, kind, **f):
    if kind == "exec":
      r = subprocess.run(["bash", "-c", f["command"]], cwd=self.workdir, capture_output=True,
                         text=True, timeout=60)
      return {"exit_code": r.returncode, "output": r.stdout + r.stderr}
    path = pathlib.Path(f["path"] if f["path"].startswith("/") else f"{self.workdir}/{f['path']}")
    if kind == "read_file":
      return {"data": path.read_bytes()}
    if kind == "write_file":
      path.parent.mkdir(parents=True, exist_ok=True)
      c = f["content"]
      path.write_bytes(c if isinstance(c, bytes) else c.encode())
      return {"size": path.stat().st_size}
    raise AssertionError(kind)

  async def exec(self, command, timeout_sec=120):
    return await self.request("exec", command=command)

  async def read_file(self, path):
    return (await self.request("read_file", path=path))["data"]

  async def write_file(self, path, content, append=False):
    return (await self.request("write_file", path=path, content=content))["size"]

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, i, o, c):
    self.usages.append((i, o, c))


def call(name, args, n=[0]):
  n[0] += 1
  return {"id": f"c{n[0]}", "type": "function",
          "function": {"name": name, "arguments": json.dumps(args)}}


class Msg:
  def __init__(self, content=None, tool_calls=None):
    self.content, self.tool_calls = content, tool_calls

  def model_dump(self, exclude_none=True):
    d = {"role": "assistant"}
    if self.content is not None:
      d["content"] = self.content
    if self.tool_calls:
      d["tool_calls"] = json.loads(json.dumps(self.tool_calls))
    return d


def reply(content=None, tool_calls=None):
  usage = types.SimpleNamespace(prompt_tokens=1000, completion_tokens=100,
                                prompt_tokens_details=types.SimpleNamespace(cached_tokens=800))
  return types.SimpleNamespace(usage=usage, choices=[types.SimpleNamespace(
      message=Msg(content, tool_calls), finish_reason="stop")])


def script(kw):
  msgs = kw["messages"]
  system = msgs[0]["content"]
  tools_done = sum(1 for m in msgs if m["role"] == "tool")
  last = msgs[-1].get("content") or ""
  if system.startswith("You lead"):
    if "verifier reports" in last:
      return reply('{"experiments": [], "deliverables": []}')
    return reply(json.dumps({
        "experiments": [
            {"id": "E1", "question": "Roof live load?", "discipline": "structural",
             "hypothesis": {"value": 1.0, "range": [0.5, 1.5], "unit": "kN/m**2"}, "depends_on": []},
            {"id": "E2", "question": "Load on 6 m strip?", "discipline": "structural",
             "hypothesis": {"value": 6, "range": [3, 9], "unit": "kN/m"},
             "depends_on": [{"id": "E1", "provisional": False}]}],
        "deliverables": [{"path": "out/result.txt", "format": "txt", "content": "loads"}]}))
  if system.startswith("You verify inputs"):
    req = json.loads(msgs[1]["content"].split("Request:\n", 1)[1].split("\n\nReply only", 1)[0])
    truth = {"LL": {"value": 20, "unit": "psf"}, "W": {"value": 6, "unit": "m"}}
    return reply(json.dumps({"items": [{"id": i["id"], **truth.get(i["id"], {"found": False,
                                                                           "reason": "?"})}
                                       for i in req["items"]]}))
  if system.startswith("You are an expert structural engineer"):
    expdir = system.split("Work only in ")[1].split(";")[0]
    first = "Roof live load?" in msgs[1]["content"]
    if first:
      steps = [
          call("register_input", {"entry_json": json.dumps({
              "type": "value", "id": "LL", "quantity": "area_load", "value": 20, "unit": "psf",
              "source": {"file": "spec.txt", "quote": "Roof live load 20 psf"}})}),
          call("calc", {"expression": "LL.to('kN/m**2')", "variables_json": '{"LL": "LL"}',
                        "result_unit": "", "quantity": "area_load", "store_as": "LL_si"}),
          call("write_file", {"path": f"{expdir}/findings.json", "content": json.dumps(
              {"answer": "0.958 kN/m2", "value": 0.9576, "unit": "kN/m**2", "register_ids": ["LL_si"]})}),
          call("write_file", {"path": "out/result.txt", "content": "not allowed"}),
      ]
    else:
      steps = [
          call("calc", {"expression": "q * w", "variables_json": '{"q": "LL_si", "w": "W"}',
                        "result_unit": "kN/m", "quantity": "line_load", "store_as": ""}),
          call("write_file", {"path": f"{expdir}/findings.json", "content": json.dumps(
              {"answer": "unverified width", "value": None, "unit": "kN/m"})}),
      ]
    if tools_done < len(steps):
      return reply(None, [steps[tools_done]])
    return reply("done")
  if system.startswith("You are an expert engineer writing"):
    if tools_done == 0:
      return reply(None, [call("write_file", {"path": "out/result.txt", "content": "0.958 kN/m2"})])
    return reply("result.txt written")
  if system.startswith("You check"):
    return reply("PASS")
  raise AssertionError(system[:60])


class FakeCompletions:
  async def create(self, **kw):
    return script(kw)


@pytest.fixture
def flow(tmp_path, monkeypatch):
  (tmp_path / "work").mkdir()
  (tmp_path / "work" / "spec.txt").write_text("Roof live load 20 psf per ASCE 7.")
  monkeypatch.setattr(tools_mod, "TASK_TMP", str(tmp_path / "tasktmp"))
  monkeypatch.setattr(lab_mod, "TASK_TMP", str(tmp_path / "tasktmp"))
  monkeypatch.setenv("LAB_HARNESS_TMP", str(tmp_path / "harness"))
  fake = types.SimpleNamespace(chat=types.SimpleNamespace(completions=FakeCompletions()))
  monkeypatch.setattr(agent_mod, "client", lambda: fake)
  return tmp_path


def test_lab_flow(flow, capsys):
  sess = FakeSession(flow)
  out = asyncio.run(lab_mod.solve(sess))
  assert out == "result.txt written"
  assert (flow / "work" / "out" / "result.txt").read_text() == "0.958 kN/m2"
  trace = [json.loads(l) for l in (flow / "harness" / "s1" / "trace.jsonl").read_text().splitlines()]
  ev = [(e["event"], e["category"], e["experiment"], e["role"]) for e in trace]
  # E1 verified its input through the UNIT_CHECKER, in E1's context
  assert any(e[0] == "check_pass" and e[2] == "E1" and e[3] == "scientist" for e in ev)
  assert any(e[0] == "model_call" and e[2] == "E1" and e[3] == "unit_checker" for e in ev)
  # the scientist may not write deliverables
  assert ("gate_reject", None, "E1", "scientist") in ev
  # E2 used an unregistered width -> gate_reject unverified_input in E2
  assert ("gate_reject", "unverified_input", "E2", "scientist") in ev
  # experiments ran in order: E1 ended before E2 started
  starts = [e for e in trace if e["event"] in ("experiment_start", "experiment_end")]
  assert [(e["event"], e["experiment"]) for e in starts][:2] == [
      ("experiment_start", "E1"), ("experiment_end", "E1")]
  end = trace[-1]
  assert end["event"] == "task_end" and end["details"]["score"] == "n/a"
  assert end["details"]["cost_by_role"]["unit_checker"]["cost"] > 0
  assert "TRACE " in capsys.readouterr().out
  e1 = next(e for e in trace if e["event"] == "experiment_end" and e["experiment"] == "E1")
  assert e1["details"]["in_hypothesis"] is True
