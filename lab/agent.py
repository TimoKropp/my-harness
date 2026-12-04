"""Tool-calling loop (from plan-verify), with a pluggable tool dispatcher,
usage accounting (ledger) and trace events."""

import asyncio
import json
import os
import re

import openai

from lab.trace import CONTEXT

MODEL = os.environ.get("MODEL_NAME", "n/a")
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high")
WRAP_UP_SEC = 240
WRAP_UP = {"role": "user", "content": "Time is up for this step. Stop and reply with your answer."}
RESULT_CHARS = 20_000
RETRY_WAITS = (5, 15, 30, 60, 120)
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)", re.I)
CUT_KEEP = 1000
MAX_NUDGES = 3
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
# optional cap on model turns per agent step (MAX_TURNS); unset = no cap
MAX_TURNS = int(os.environ["MAX_TURNS"]) if os.environ.get("MAX_TURNS") else None
CACHE_MARK = "claude" in MODEL.lower()

_client = None


def client():
  global _client
  if _client is None:
    _client = openai.AsyncOpenAI(max_retries=5, timeout=1800)
  return _client


def tool(name, description, **params):
  """OpenAI function tool; params: name -> JSON type or (type, description)."""
  props = {}
  for k, v in params.items():
    t, d = (v, "") if isinstance(v, str) else v
    props[k] = {"type": t, **({"description": d} if d else {})}
  return {"type": "function", "function": {
      "name": name, "description": description,
      "parameters": {"type": "object", "properties": props, "required": list(params)}}}


def clip(text):
  if len(text) <= RESULT_CHARS:
    return text
  half = RESULT_CHARS // 2
  return f"{text[:half]}\n[... {len(text) - RESULT_CHARS} characters cut ...]\n{text[-half:]}"


def marked(messages):
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {**m, "content": [{"type": "text", "text": content,
                                   "cache_control": {"type": "ephemeral"}}]}
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


async def shorten(session, messages):
  long = [n for n, m in enumerate(messages)
          if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP]
  if not long:
    return False
  cut = long[: max(1, len(long) // 2)]
  for n in cut:
    messages[n]["content"] = (messages[n]["content"][:CUT_KEEP]
                              + "\n[... cut to save context; run the tool again if needed]")
  await session.log(f"context full: cut {len(cut)} old tool results")
  return True


async def recover(session, messages, exc, waits, until):
  status = getattr(exc, "status_code", None)
  if status == 400 and CONTEXT_FULL.search(str(exc)):
    return await shorten(session, messages)
  wait = next(waits, None)
  if wait is None or not (status is None or status in (408, 409, 429) or status >= 500):
    return False
  left = session.time_left()
  if left is not None and left > until:
    wait = min(wait, left - until)
  await session.log(f"model call failed ({str(exc)[:200]}); again in {wait:.0f} s")
  await asyncio.sleep(wait)
  return True


def conversation(system, prompt):
  return [{"role": "system", "content": system}, {"role": "user", "content": prompt}]


async def agent(lab, messages, tools, dispatch, until, final=False):
  """Runs the loop until the model answers without a tool call.

  lab: provides session, ledger, tracer. dispatch(name, args) -> str.
  until: remaining task seconds at which this step wraps up.
  """
  session = lab.session
  nudges, head, waits, turns = 0, "", iter(RETRY_WAITS), 0
  timed_out = False
  while True:
    left = session.time_left()
    wrap_up = (left is not None and left < until) or (MAX_TURNS is not None and turns >= MAX_TURNS)
    if wrap_up and not timed_out:
      timed_out = True
      lab.tracer.emit("timeout", "timeout", reason="step wrap-up",
                      left_sec=None if left is None else round(left), until_sec=round(until))
    if wrap_up and messages[-1:] != [WRAP_UP]:
      messages.append(dict(WRAP_UP))
    if left is None:
      timeout = None
    elif wrap_up:
      timeout = max(1, min(WRAP_UP_SEC, left))
    else:
      timeout = left - until
    try:
      reply = await asyncio.wait_for(
          client().chat.completions.create(
              model=MODEL, messages=marked(messages), tools=tools,
              tool_choice="none" if wrap_up else "auto", reasoning_effort=EFFORT,
              max_completion_tokens=MAX_OUTPUT_TOKENS),
          timeout)
    except asyncio.TimeoutError:
      if wrap_up:
        return head
      continue
    except openai.APIError as exc:
      if await recover(session, messages, exc, waits, until):
        continue
      raise
    waits = iter(RETRY_WAITS)
    turns += 1
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      cached = getattr(details, "cached_tokens", 0) or 0
      await session.usage(MODEL, reply.usage.prompt_tokens, reply.usage.completion_tokens, cached)
      cost = lab.ledger.record(reply.usage.prompt_tokens, reply.usage.completion_tokens, cached)
      lab.tracer.emit("model_call", None, input=reply.usage.prompt_tokens, cached=cached,
                      output=reply.usage.completion_tokens,
                      cost_usd=None if cost is None else round(cost, 6))
    message, cut = reply.choices[0].message, reply.choices[0].finish_reason == "length"
    text = head + (message.content or "")
    if final and text:
      session.final_message = text
    turn = message.model_dump(exclude_none=True)
    if wrap_up or not message.tool_calls:
      turn.pop("tool_calls", None)
      if message.content:
        messages.append(turn)
      if wrap_up or (message.content and not cut) or nudges == MAX_NUDGES:
        return text
      nudges, head = nudges + 1, text
      messages.append({"role": "user", "content": (
          "Your reply was cut off; continue where it stopped." if cut
          else "Continue, and finish with your answer.")})
      continue
    nudges, head = 0, ""
    messages.append(turn)
    for call in turn["tool_calls"]:
      fn = call["function"]
      try:
        args = json.loads(fn["arguments"] or "{}")
        if not isinstance(args, dict):
          raise TypeError("not a JSON object")
        fn["arguments"] = json.dumps(args, allow_nan=False)
        content = await dispatch(fn["name"], args)
      except (TypeError, ValueError) as exc:
        fn["arguments"] = "{}"
        content = f"error: the arguments are not a JSON object ({exc}); send the call again"
      await session.log(f"[{CONTEXT.get().get('role')}/{CONTEXT.get().get('experiment')}] "
                        f"{fn['name']} {fn['arguments'][:200]}")
      messages.append({"role": "tool", "tool_call_id": call["id"], "content": clip(content)})
    if left is not None:
      messages[-1]["content"] += (
          f"\n[{int((session.time_left() - until) // 60)} minutes left for this step]")
