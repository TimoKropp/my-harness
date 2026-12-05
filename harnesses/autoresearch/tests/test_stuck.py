"""Stuck detection with fake tool calls (no model calls)."""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from stuck import NUDGE, WRAP, StuckDetector  # noqa: E402


def feed(det, calls):
  """calls: (name, args, result) tuples; returns the patterns found, one per call."""
  return [det.add(*c) for c in calls]


A = ("bash", {"command": "ls /data"}, "exit code 2\nls: cannot access '/data'")
B = ("read_file", {"path": "/data/x.csv"}, "error: cannot read /data/x.csv")


def test_same_call_three_times_is_stuck():
  hits = feed(StuckDetector(3), [A, A, A])
  assert hits[:2] == [None, None]
  assert hits[2] == "bash repeated 3x with the same result"


def test_alternating_calls_are_stuck():
  hits = feed(StuckDetector(3), [A, B, A, B])
  assert hits[:3] == [None, None, None]
  assert hits[3] == "bash and read_file alternating 2x with the same results"


def test_normal_progress_is_no_false_alarm():
  calls = [("bash", {"command": f"python step{i}.py"}, f"ok {i}") for i in range(20)]
  # same command, but the result changes each time (new information)
  calls += [("bash", {"command": "python solve.py"}, f"residual {10 ** -i}") for i in range(6)]
  # same file read three times, with an edit in between: A, E, A, E', A
  edit = lambda n: ("edit_file", {"path": "c.md", "old": f"v{n}", "new": f"v{n + 1}"}, "edited")  # noqa: E731
  read = ("read_file", {"path": "c.md"}, "content")
  calls += [read, edit(1), read, edit(2), read]
  assert not any(feed(StuckDetector(3), calls))


def test_repeats_setting_changes_threshold():
  assert feed(StuckDetector(4), [A, A, A]) == [None, None, None]
  assert feed(StuckDetector(4), [A, A, A, A])[-1]
  assert not any(feed(StuckDetector(4), [A, B, A, B]))  # needs A,B,A,B,A,B
  assert feed(StuckDetector(4), [A, B, A, B, A, B])[-1]


def test_second_detection_within_10_steps_wraps_up():
  det = StuckDetector(3)
  assert feed(det, [A, A, A])[-1] and det.message() == NUDGE
  assert feed(det, [B, B, B])[-1] and det.message() == WRAP


def test_detection_after_more_than_10_steps_nudges_again():
  det = StuckDetector(3)
  assert feed(det, [A, A, A])[-1] and det.message() == NUDGE
  feed(det, [("bash", {"command": f"step {i}"}, str(i)) for i in range(9)])
  assert feed(det, [B, B, B])[-1] and det.message() == NUDGE


def test_agent_loop_nudges_then_wraps_up(monkeypatch):
  """run_agent with a scripted model that repeats one failing call."""
  import asyncio
  import json
  import time
  import types

  monkeypatch.setenv("MODEL_NAME", "m")
  import agent

  seen = []

  async def create(**kw):
    seen.append(kw["messages"][-1]["content"])
    if kw["tool_choice"] == "none":
      msg = types.SimpleNamespace(content="best answer", tool_calls=None)
    else:
      call = {"id": "c", "type": "function",
              "function": {"name": "bash", "arguments": json.dumps({"command": "ls /data"})}}
      msg = types.SimpleNamespace(content=None, tool_calls=[call])
    msg.model_dump = lambda exclude_none=True, m=msg: {
        "role": "assistant", **({"content": m.content} if m.content else {}),
        **({"tool_calls": json.loads(json.dumps(m.tool_calls))} if m.tool_calls else {})}
    return types.SimpleNamespace(usage=None, choices=[types.SimpleNamespace(
        message=msg, finish_reason="stop")])

  monkeypatch.setattr(agent, "_client", types.SimpleNamespace(
      chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create))))
  events, lines = [], []

  async def log(line):
    lines.append(line)

  async def book(*_):
    pass

  rt = types.SimpleNamespace(model="m", effort="high", max_out=100, log=log, book=book,
                             emit=lambda e, **f: events.append((e, f)),
                             ledger=types.SimpleNamespace(total=lambda: 0.0, known=False))

  async def execute(name, args):
    return "exit code 2\nls: cannot access '/data'"

  bash = [agent.tool("bash", "Run a command.", command="string")]
  text = asyncio.run(agent.run_agent(rt, "researcher", "sys", "task", bash, execute,
                                     time.monotonic() + 600))
  stuck = [l for l in lines if l.startswith("STUCK:")]
  assert len(stuck) == 2
  assert seen.count(NUDGE) == 1 and seen[-1] == WRAP
  assert text == "best answer"
  assert [f["wrap"] for e, f in events if e == "stuck"] == [False, True]
