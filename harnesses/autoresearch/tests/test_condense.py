"""Context condenser with fake message lists (no model calls)."""

import asyncio
import copy
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import condense  # noqa: E402


def conversation(turns, result_chars=3000, unread=1):
  """System, task, then `turns` assistant turns, each with one tool result.

  The last `unread` turns' results come after the last assistant message
  (the model has not read them yet).
  """
  msgs = [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]
  for t in range(turns):
    msgs.append({"role": "assistant", "content": f"turn {t}", "tool_calls": [
        {"id": f"c{t}", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]})
    msgs.append({"role": "tool", "tool_call_id": f"c{t}", "content": f"result {t} " + "x" * result_chars})
  return msgs


def run(msgs, tokens, notes="goal: G; ran: ls; results: R; open: P", threshold=100):
  asked, logged = [], []

  async def ask(history):
    asked.append(history)
    return notes

  async def log(line):
    logged.append(line)

  changed = asyncio.run(condense.condense(msgs, tokens, ask, log, threshold=threshold))
  return changed, asked, logged


def test_below_threshold_changes_nothing():
  msgs = conversation(30)
  before = copy.deepcopy(msgs)
  changed, asked, logged = run(msgs, tokens=50)
  assert not changed and not asked and not logged and msgs == before


def test_condensing_keeps_the_last_10_turns():
  msgs = conversation(30)
  kept = copy.deepcopy(msgs[-20:])  # the last 10 assistant turns with their results
  changed, asked, logged = run(msgs, tokens=200_000)
  assert changed and len(asked) == 1
  assert msgs[:2] == [{"role": "system", "content": "sys"}, {"role": "user", "content": "task"}]
  assert msgs[2]["role"] == "user" and msgs[2]["content"].startswith(condense.NOTES_HEAD)
  assert "goal: G" in msgs[2]["content"]
  assert msgs[3:] == kept  # unchanged, including the unread last tool result
  assert len(msgs) == 3 + 20
  # the summary request saw the older turns and ended with the summary prompt
  assert asked[0][-1]["content"] == condense.SUMMARY_PROMPT
  assert asked[0][-2]["content"].startswith("result 19")
  assert len(logged) == 1 and logged[0].startswith("CONDENSED: 200000->")
  after = int(logged[0].split("->")[1].split()[0])
  assert after < 200_000 / 2


def test_unread_tool_results_are_never_cut():
  msgs = conversation(30)
  msgs.append({"role": "tool", "tool_call_id": "c29b", "content": "fresh " + "y" * 5000})
  unread = copy.deepcopy(msgs[-2:])  # both tool results come after the last assistant turn
  run(msgs, tokens=200_000)
  assert [m for m in msgs if m["role"] == "tool"][-2:] == unread


def test_step_one_alone_when_cutting_is_enough():
  msgs = conversation(30, result_chars=30_000)
  changed, asked, logged = run(msgs, tokens=130_000, threshold=120_000)
  assert changed and not asked  # shorten() brought it under the threshold
  assert "cut 14 tool results, summarized 0 messages" in logged[0]
  assert msgs[-1]["content"].startswith("result 29") and len(msgs[-1]["content"]) > 30_000


def test_too_few_turns_are_not_summarized():
  msgs = conversation(12, result_chars=10)
  before = copy.deepcopy(msgs)
  changed, asked, logged = run(msgs, tokens=200_000)
  assert not changed and not asked and msgs == before


def test_failed_notes_keep_the_turns():
  msgs = conversation(30, result_chars=10)
  before = copy.deepcopy(msgs)
  changed, asked, _ = run(msgs, tokens=200_000, notes=None)
  assert len(asked) == 1 and not changed and msgs == before
