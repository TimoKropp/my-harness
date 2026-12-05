"""One agent conversation: the minimal sample's tool-calling loop, generalised.

Differences to `basic/serve.py`'s solve(): the conversation ends at its own
deadline or cost cap (one tool-less wrap-up call), tools are executed by a
callback, `keep_going` can send the model back to work when it stops early,
the context condenser (condense.py) summarizes old turns past
CONDENSE_AT_TOKENS, and stuck detection (stuck.py) nudges a model that repeats
itself and ends the conversation if it keeps doing so.
"""

import asyncio
import json
import re
import time

import openai

import condense
from stuck import WRAP as STUCK_WRAP
from stuck import StuckDetector

RESULT_CHARS = 20_000  # a longer tool result loses its middle
RETRY_WAITS = (5, 15, 30, 60, 120)
MAX_NUDGES = 3
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)", re.I)
WRAP_UP = {"role": "user",
           "content": "The time or cost budget of this step is used up. Stop and reply now with your final answer."}

_client = None


def client():
  """The OpenAI-compatible client (OPENAI_BASE_URL, OPENAI_API_KEY); tests replace it."""
  global _client
  if _client is None:
    _client = openai.AsyncOpenAI(max_retries=5, timeout=1800)
  return _client


def tool(name, description, /, **params):
  return {"type": "function", "function": {
      "name": name, "description": description,
      "parameters": {"type": "object",
                     "properties": {k: {"type": v} for k, v in params.items()},
                     "required": list(params)}}}


def clip(text, n=RESULT_CHARS):
  if len(text) <= n:
    return text
  half = n // 2
  return f"{text[:half]}\n[... {len(text) - n} characters cut ...]\n{text[-half:]}"


async def announce(rt, line, event, **fields):
  """One plain line in the serve log (CONDENSED: / STUCK:), the evaluator log and the metrics."""
  print(line, flush=True)
  await rt.log(line)
  rt.emit(event, line=line, **fields)


async def run_agent(rt, role, system, user, tools, execute, deadline, cost_cap=None,
                    wrap_sec=60, keep_going=None):
  """Runs one conversation until the model answers; returns its final text.

  rt: the controller (model, effort, max_out, ledger, book(), log(), emit()).
  execute(name, args) -> str runs a tool call. deadline: time.monotonic() value.
  cost_cap: USD this conversation may spend (None: no cap).
  keep_going() -> str | None: when the model stops early, a message that sends
  it back to work (None lets it stop).
  """
  messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
  wrap_sec = min(wrap_sec, max(0.0, deadline - time.monotonic()) / 5)  # short steps wrap later
  start_cost = rt.ledger.total() or 0.0
  nudges, head, final, waits = 0, "", "", iter(RETRY_WAITS)
  detector, stuck_wrap, prompt_tokens = StuckDetector(), False, 0

  async def ask(history):  # one tool-less call for the condenser's notes
    try:
      r = await asyncio.wait_for(client().chat.completions.create(
          model=rt.model, messages=history, **({"tools": tools, "tool_choice": "none"} if tools else {}),
          reasoning_effort=rt.effort, max_completion_tokens=rt.max_out),
          max(30, deadline - time.monotonic()))
    except (openai.APIError, asyncio.TimeoutError) as exc:
      await rt.log(f"{role}: condenser notes failed ({str(exc)[:200]})")
      return None
    await rt.book(f"{role}-condense", r.usage)
    return r.choices[0].message.content if r.choices[0].finish_reason != "length" else None

  async def log_condensed(line):
    await announce(rt, f"{line} [{role}]", "condensed", role=role)

  def spent():
    return (rt.ledger.total() or 0.0) - start_cost

  while True:
    now = time.monotonic()
    wrap = stuck_wrap or now > deadline - wrap_sec or (
        cost_cap is not None and rt.ledger.known and spent() >= cost_cap)
    if wrap and messages[-1] != WRAP_UP and not stuck_wrap:  # stuck: its own message wraps up
      messages.append(dict(WRAP_UP))
    timeout = wrap_sec + 120 if wrap else max(5, deadline - wrap_sec - now)
    hard = rt.left() - 10 if hasattr(rt, "left") else timeout  # never past the task deadline
    if hard < 5:
      return final
    timeout = min(timeout, hard)
    try:
      tool_args = {"tools": tools, "tool_choice": "none" if wrap else "auto"} if tools else {}
      t_call = time.monotonic()
      reply = await asyncio.wait_for(client().chat.completions.create(
          model=rt.model, messages=messages, **tool_args, reasoning_effort=rt.effort,
          max_completion_tokens=rt.max_out), timeout)
      rt.slowest_call = max(getattr(rt, "slowest_call", 0.0), time.monotonic() - t_call)
    except asyncio.TimeoutError:
      if wrap:
        return final
      continue  # the next round is the wrap-up
    except openai.APIError as exc:
      status = getattr(exc, "status_code", None)
      if status == 400 and CONTEXT_FULL.search(str(exc)) and condense.shorten(messages):
        await rt.log(f"{role}: context full, cut old tool results")
        continue
      wait = next(waits, None)
      if wait is None or not (status is None or status in (408, 409, 429) or status >= 500):
        rt.emit("model_error", role=role, status=status, error=str(exc)[:300])
        return final
      await rt.log(f"{role}: model call failed ({str(exc)[:200]}); again in {wait} s")
      await asyncio.sleep(min(wait, max(1, deadline - time.monotonic())))
      continue
    waits = iter(RETRY_WAITS)
    await rt.book(role, reply.usage)
    prompt_tokens = getattr(reply.usage, "prompt_tokens", 0) or 0
    msg, cut = reply.choices[0].message, reply.choices[0].finish_reason == "length"
    text = head + (msg.content or "")
    if text:
      final = text
    turn = msg.model_dump(exclude_none=True)  # keeps Gemini's thought signatures
    if wrap or not msg.tool_calls:
      turn.pop("tool_calls", None)
      if wrap:
        return final
      if msg.content and not cut:
        more = keep_going() if keep_going else None
        if asyncio.iscoroutine(more):
          more = await more
        if not more:
          return final
        messages += [turn, {"role": "user", "content": more}]
        nudges, head = 0, ""
        continue
      if nudges == MAX_NUDGES:
        return final
      nudges, head = nudges + 1, text
      if msg.content:
        messages.append(turn)
      messages.append({"role": "user", "content": (
          "Your reply was cut off; continue where it stopped." if cut
          else "Continue the task, and finish with your answer.")})
      continue
    nudges, head = 0, ""
    messages.append(turn)
    stuck = None
    for call in turn["tool_calls"]:
      fn = call["function"]
      try:
        args = json.loads(fn.get("arguments") or "{}")
        if not isinstance(args, dict):
          raise TypeError("not a JSON object")
        fn["arguments"] = json.dumps(args, allow_nan=False)
        result = await execute(fn["name"], args)
      except (TypeError, ValueError) as exc:
        fn["arguments"] = "{}"
        result = f"error: the arguments are not a JSON object ({exc}); send the call again"
      messages.append({"role": "tool", "tool_call_id": call["id"], "content": clip(str(result))})
      stuck = detector.add(fn["name"], json.loads(fn["arguments"]), result) or stuck
    left = max(0, int((deadline - time.monotonic()) // 60))
    budget = (f", ${max(0.0, cost_cap - spent()):.2f} of the cost budget"
              if cost_cap is not None and rt.ledger.known else "")
    messages[-1]["content"] += f"\n[{left} min{budget} left in this step]"
    if stuck:
      advice = detector.message()
      stuck_wrap = advice == STUCK_WRAP
      await announce(rt, f"STUCK: {stuck} [{role}]", "stuck", role=role, wrap=stuck_wrap)
      messages.append({"role": "user", "content": advice})
    await condense.condense(messages, prompt_tokens, ask, log_condensed)
