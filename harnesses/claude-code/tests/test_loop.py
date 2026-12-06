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


def fresh_serve(monkeypatch):
  monkeypatch.setenv("MODEL_NAME", "gemini-3.8-flash")
  monkeypatch.setenv("OPENAI_API_KEY", "test-dummy")
  for m in ("serve", "tools", "prompts"):
    sys.modules.pop(m, None)
  monkeypatch.syspath_prepend(str(HERE))
  import serve
  return serve


def test_gate_sends_back_failing_scenarios(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  from test_scenarios import setup
  d = tmp_path / "scen"
  setup(d)
  monkeypatch.setattr(serve.T, "SCENARIOS", str(HERE / "scenarios.py"))
  monkeypatch.setattr(serve.T, "SCENARIO_DIR", str(d))
  req = tmp_path / "requirements.md"
  monkeypatch.setattr(serve, "REQ_FILE", str(req))
  req.write_text("- [x] everything | task | checked\n")
  agent = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS, None)
  agent.gated = True
  back = asyncio.run(agent.gate())
  assert "Scenarios: the cases have not been run" in back
  asyncio.run(agent.tools.run("Scenarios", {"action": "run"}))
  back = asyncio.run(agent.gate())
  assert "Scenarios: check equilibrium (conservation) fails in 1 case(s), e.g. c3" in back
  (d / "model.py").write_text((d / "model.py").read_text().replace("/ 2   #", "/ 1   #"))
  (d / "spec.json").write_text((d / "spec.json").read_text().replace("<= 12", "<= 20"))
  asyncio.run(agent.tools.run("Scenarios", {"action": "run"}))
  assert asyncio.run(agent.gate()) is None  # checklist done, scenarios clean: may finish


def test_cost_stop(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  monkeypatch.setattr(serve, "SOFT_USD", 2.3)
  monkeypatch.setattr(serve, "HARD_USD", 2.7)
  agent = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS, None)
  serve.LEDGER["usd"] = 2.0
  assert "cost budget" not in agent.reminders()
  serve.LEDGER["usd"] = 2.4
  note = agent.reminders()
  assert "cost budget is nearly used ($2.40)" in note and "Before you finish" in note
  assert "cost budget" not in agent.reminders()  # once
  serve.LEDGER["usd"] = 2.8
  seen = []

  async def create(**kw):
    seen.append(kw["tool_choice"])
    return reply("Summary: stopped at the cost limit.")
  monkeypatch.setattr(serve, "client", types.SimpleNamespace(chat=types.SimpleNamespace(
      completions=types.SimpleNamespace(create=create))))
  assert asyncio.run(agent.run()).startswith("Summary")
  assert seen == ["none"]  # one call, no tools: the wrap-up
  serve.LEDGER["usd"] = 0.0


def test_deliverable_dirs(monkeypatch):
  serve = fresh_serve(monkeypatch)
  text = ("You are working in `/data/task`; write your deliverable to "
          "`/data/task/output/submission.zip`. Notes go to deliverables/notes.md; see specs/wind.md.")
  assert serve.deliverable_dirs(text, "/data/task") == ["/data/task/output",
                                                        "/data/task/deliverables"]
  assert serve.deliverable_dirs("create mcp.txt in /app", "/app") == []


def tail_agent(serve, tmp_path, monkeypatch):
  out = tmp_path / "output"
  out.mkdir()
  monkeypatch.setattr(serve, "REQ_FILE", str(tmp_path / "requirements.md"))
  monkeypatch.setattr(serve, "SNAP_DIR", str(tmp_path / "snaps"))
  monkeypatch.setattr(serve.T, "SCENARIO_DIR", str(tmp_path / "no-scenarios"))
  agent = serve.Agent(FakeSession(tmp_path), "sys", "task", serve.MAIN_TOOLS, None)
  agent.deliv = [str(out)]
  return agent, out


def turns(agent, n):
  """Advances n turns, running the tail check on each; returns the reminders given."""
  notes = []
  for _ in range(n):
    agent.turn += 1
    note = asyncio.run(agent.tail())
    if note:
      notes.append(note)
  return notes


def test_tail_ready_proposal_plateau_and_restore(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  serve.LEDGER["usd"] = 1.0
  agent, out = tail_agent(serve, tmp_path, monkeypatch)
  notes = turns(agent, 3)  # no deliverables yet, $1.00 spent: write a first version
  assert len(notes) == 1 and "Write a complete first version" in notes[0]
  (out / "submission.zip").write_text("v1")
  notes = turns(agent, 15)  # settled, no checklist: the requirements check is asked for once
  assert len(notes) == 1 and "requirements check now" in notes[0] and agent.gate_reminded
  assert agent.ready is None and not agent.stop_reason
  (tmp_path / "requirements.md").write_text("- [x] zip | task | listed\n")
  notes = turns(agent, 3)
  assert notes and "checklist is complete" in notes[0]
  assert agent.ready["snap"] and pathlib.Path(agent.ready["snap"]).exists()
  turns(agent, serve.PLATEAU_TURNS)
  assert agent.stop_reason.startswith("no change to the deliverables")
  # a late change that breaks the checklist is undone at the end
  (out / "submission.zip").write_text("broken")
  (tmp_path / "requirements.md").write_text("- [x] zip | task | listed\n- [ ] PDF | spec | 3 pages\n")
  asyncio.run(agent.finalize())
  assert (out / "submission.zip").read_text() == "v1"
  assert any("restored" in l for l in agent.s.logs)
  serve.LEDGER["usd"] = 0.0


def test_tail_polish_budget_and_good_final_state_kept(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  serve.LEDGER["usd"] = 1.0
  agent, out = tail_agent(serve, tmp_path, monkeypatch)
  (out / "submission.zip").write_text("v1")
  (tmp_path / "requirements.md").write_text("- [x] zip | task | listed\n")
  assert "checklist is complete" in turns(agent, 3)[0]
  for n in range(5):  # keeps changing the deliverables (no plateau) while spending
    (out / "submission.zip").write_text(f"v{n + 2}")
    serve.LEDGER["usd"] += 0.06
    turns(agent, 3)
  assert agent.stop_reason.endswith("spent since they were ready")
  asyncio.run(agent.finalize())
  assert (out / "submission.zip").read_text() == "v6"  # still passes: kept
  serve.LEDGER["usd"] = 0.0


def test_deliverables_first(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  serve.LEDGER["usd"] = 0.5
  agent, out = tail_agent(serve, tmp_path, monkeypatch)
  assert turns(agent, 6) == []  # below $0.80 and 25 minutes
  serve.LEDGER["usd"] = 0.9
  first = turns(agent, 6)
  assert len(first) == 1 and "No deliverable exists yet ($0.90" in first[0]
  assert str(out) in first[0]
  serve.LEDGER["usd"] = 1.7
  second = turns(agent, 3)
  assert len(second) == 1 and "Stop the analysis now" in second[0]
  serve.LEDGER["usd"] = 5.0
  assert turns(agent, 9) == []  # two reminders at most
  (tmp_path / "b").mkdir()
  agent2, _ = tail_agent(serve, tmp_path / "b", monkeypatch)
  serve.LEDGER["usd"] = 0.0
  agent2.started -= serve.FIRST_SEC + 1  # time alone also triggers it
  assert "No deliverable exists yet" in turns(agent2, 3)[0]


def test_gate_lists_opened_documents(tmp_path, monkeypatch):
  serve = fresh_serve(monkeypatch)
  monkeypatch.setattr(serve.T, "OPENED", {})
  agent, out = tail_agent(serve, tmp_path, monkeypatch)
  (tmp_path / "spec.pdf").write_text("x")
  asyncio.run(agent.tools.run("Read", {"file_path": str(tmp_path / "specs.md")}))
  asyncio.run(agent.tools.run("Bash", {"command": f"python3 -c 'open(\"{tmp_path}/spec.pdf\")'; "
                                                  f"ls {out}/submission.zip"}))
  asyncio.run(agent.tools.run("Bash", {"command": "cat crit/criteria.pdf /tmp/claude-code/x.md"}))
  prompt = agent.gate_prompt()
  assert "Documents you opened during this run" in prompt
  assert f"- {tmp_path}/spec.pdf (opened 1x)" in prompt
  assert f"{tmp_path}/crit/criteria.pdf" in prompt  # relative paths resolved
  assert "submission.zip" not in prompt and "/tmp/claude-code/x.md" not in prompt
