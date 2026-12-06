"""The agent loop with a scripted model: parallel tools, a subagent, reminders, compaction."""

import asyncio
import json
import pathlib
import sys
import types

import pytest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

from test_tools import FakeSession  # noqa: E402


class Msg:
  def __init__(self, content=None, calls=()):
    self.content = content
    self.tool_calls = [types.SimpleNamespace(id=f"c{n}") for n, _ in enumerate(calls)] or None
    self._calls = [{"id": f"c{n}-{name}", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)}}
                   for n, (name, args) in enumerate(calls)]

  def model_dump(self, exclude_none=True):
    d = {"role": "assistant", "content": self.content}
    if self._calls:
      d["tool_calls"] = [json.loads(json.dumps(c)) for c in self._calls]
    return {k: v for k, v in d.items() if v is not None}


def reply(content=None, calls=(), prompt_tokens=1000):
  usage = types.SimpleNamespace(prompt_tokens=prompt_tokens, completion_tokens=10,
                                prompt_tokens_details=None)
  return types.SimpleNamespace(usage=usage, choices=[types.SimpleNamespace(
      message=Msg(content, calls), finish_reason="stop")])


class Script:
  def __init__(self, work, req_file=None):
    self.work = work
    self.req_file = req_file
    self.gates = 0
    self.calls = []  # (role, tool names offered)
    self.compactions = 0

  async def create(self, **kw):
    msgs = kw["messages"]
    if len(self.calls) > 40:
      raise RuntimeError("scripted model looped")
    system = msgs[0]["content"]
    sub = system.startswith("You are a read-only research subagent")
    self.calls.append(("sub" if sub else "main",
                       sorted(t["function"]["name"] for t in kw["tools"])))
    last = msgs[-1].get("content") or ""
    if "Your context is nearly full" in last:
      self.compactions += 1
      return reply("1. Primary request: write out/answer.md\n5. Results: Todos have been modified; "
                   "Report: Exposure C; Created out/answer.md (Exposure: B)\n8. Next step: fix "
                   "the exposure to C", prompt_tokens=10)
    if "Before you finish" in last:  # the finish gate: write the checklist, then finish again
      self.gates += 1
      return reply(None, [("Write", {"file_path": self.req_file, "content":
                                     "- [x] out/answer.md exists | task | Read it\n"})])
    tool_text = "\n".join(m.get("content") or "" for m in msgs if m["role"] in ("tool", "user"))
    if sub:  # explore subagent: one search, then its report
      if "wind.md" not in tool_text:
        return reply(None, [("Grep", {"pattern": "Exposure", "output_mode": "content"})])
      return reply("Report: Exposure C, specs/wind.md line 2")
    if "Todos have been modified" not in tool_text:
      return reply(None, [("TodoWrite", {"todos": [
          {"content": "Find exposure", "status": "in_progress"},
          {"content": "Write answer", "status": "pending"}]}),
          ("Glob", {"pattern": "**/*.md"}), ("Read", {"file_path": "specs/wind.md"})])
    if "Report: Exposure C" not in tool_text:
      return reply(None, [("Task", {"description": "find exposure", "subagent_type": "explore",
                                    "prompt": "Find the exposure category and its source."})])
    if "Created" not in tool_text:
      return reply(None, [("Write", {"file_path": "out/answer.md", "content": "Exposure: B\n"})],
                   prompt_tokens=999_999)  # triggers compaction after this turn
    if "Edited" not in tool_text:
      return reply(None, [("Edit", {"file_path": "out/answer.md", "old_string": "B",
                                    "new_string": "C"})])
    return reply("Done: out/answer.md (exposure C from specs/wind.md).")


@pytest.fixture()
def agent_run(tmp_path, monkeypatch):
  (tmp_path / "specs").mkdir()
  (tmp_path / "specs" / "wind.md").write_text("Basic wind speed V = 115 mph\nExposure C\n")
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("OPENAI_API_KEY", "test-dummy")  # no model calls: the client is replaced
  monkeypatch.setenv("COMPACT_AT_TOKENS", "500000")
  for m in ("serve", "tools", "prompts"):
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import serve
  req = tmp_path / "req" / "requirements.md"
  monkeypatch.setattr(serve, "REQ_FILE", str(req))
  script = Script(tmp_path, str(req))
  monkeypatch.setattr(serve, "client", types.SimpleNamespace(chat=types.SimpleNamespace(
      completions=types.SimpleNamespace(create=script.create))))
  session = FakeSession(tmp_path, "Find the exposure category; write it to out/answer.md.")
  final = asyncio.run(serve.solve(session))
  return final, session, script, tmp_path


def test_main_loop_with_subagent_and_compaction(agent_run):
  final, session, script, work = agent_run
  assert final.startswith("Done: out/answer.md")
  assert (work / "out" / "answer.md").read_text() == "Exposure: C\n"  # Write, then Edit after compaction
  roles = [r for r, _ in script.calls]
  assert "sub" in roles
  main_tools = next(t for r, t in script.calls if r == "main")
  sub_tools = next(t for r, t in script.calls if r == "sub")
  assert "Task" in main_tools and "Task" not in sub_tools and "Write" not in sub_tools
  assert script.compactions == 1
  assert any("COMPACTED" in l for l in session.logs)
  assert any("Task done: find exposure" in l for l in session.logs)
  assert len(session.usages) >= 6
  assert script.gates == 1 and any("finish gate passed" in l for l in session.logs)


def test_parallel_read_only_calls(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("OPENAI_API_KEY", "test-dummy")  # no model calls: the client is replaced
  for m in ("serve", "tools", "prompts"):
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import serve
  agent = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS, None)
  order = []

  async def slow(call):
    name = call["function"]["name"]
    order.append(("start", name))
    await asyncio.sleep(0.05)
    order.append(("end", name))
    return name

  agent.run_call = slow
  calls = [{"function": {"name": n, "arguments": "{}"}} for n in ("Read", "Grep", "Write", "Read")]
  out = asyncio.run(agent.run_calls(calls))
  assert out == ["Read", "Grep", "Write", "Read"]  # results in call order
  assert order[:2] == [("start", "Read"), ("start", "Grep")]  # the two read-only ones together
  assert order.index(("start", "Write")) > order.index(("end", "Grep"))  # writes wait


def test_finish_gate_rounds(tmp_path, monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("OPENAI_API_KEY", "test-dummy")
  for m in ("serve", "tools", "prompts"):
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import serve
  req = tmp_path / "requirements.md"
  monkeypatch.setattr(serve, "REQ_FILE", str(req))
  agent = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS,
                      __import__("time").monotonic() + 3600)
  gate = lambda: asyncio.run(agent.gate())  # noqa: E731
  assert "Before you finish" in gate()  # first attempt: instructions
  assert "does not exist" in gate()  # no checklist yet
  req.write_text("- [x] zip exists | task | listed\n- [ ] PDF has 4+ pages | spec 1.6 | has 3\n")
  back = gate()
  assert "1 open item" in back and "PDF has 4+ pages" in back
  assert gate() is None  # GATE_ROUNDS (2) used up: let it finish
  agent2 = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS, None)
  agent2.gated = True
  req.write_text("- [x] zip exists | task | listed\n- [x] PDF pages | spec | 7\n")
  assert asyncio.run(agent2.gate()) is None  # all checked: passes
  sub = serve.Agent(FakeSession(tmp_path), "sys", "task", ["Read"], None, label="main>explore")
  assert asyncio.run(sub.gate()) is None  # subagents are never gated
