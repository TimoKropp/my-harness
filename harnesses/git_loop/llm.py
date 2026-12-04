"""Tool-calling agent loop for one role (adapted from the plan-verify sample).

Differences to plan-verify: the model is chosen per role, every call is booked
in the ledger and emitted as a metric, and a step ends at its own deadline,
turn limit or the cost budget with one tool-less wrap-up call.
"""

import asyncio
import json
import re
import time

import openai

RESULT_CHARS = 20_000
CUT_KEEP = 1000
RETRY_WAITS = (5, 15, 30, 60, 120)
WRAP_UP_SEC = 240
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)", re.I)
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
WRAP_UP = {"role": "user", "content": "Time is up for this step. Stop and reply with your answer."}

_client = None


def client():
  """The OpenAI-compatible client (OPENAI_BASE_URL, OPENAI_API_KEY); tests replace it."""
  global _client
  if _client is None:
    _client = openai.AsyncOpenAI(max_retries=5, timeout=1800)
  return _client


def effort_for(model, configured=None):
  if configured:
    return configured
  return "max" if any(m in model.lower() for m in MAX_EFFORT_MODELS) else "high"


def tool(name, description, /, **params):
  return {"type": "function", "function": {
      "name": name, "description": description,
      "parameters": {"type": "object", "properties": {k: {"type": v} for k, v in params.items()},
                     "required": list(params)}}}


def clip(text, n=RESULT_CHARS):
  if len(text) <= n:
    return text
  half = n // 2
  return f"{text[:half]}\n[... {len(text) - n} characters cut ...]\n{text[-half:]}"


def shorten(messages):
  long = [i for i, m in enumerate(messages)
          if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP]
  for i in long[: max(1, len(long) // 2)]:
    messages[i]["content"] = messages[i]["content"][:CUT_KEEP] + "\n[... cut to save context]"
  return bool(long)


async def run_agent(rt, role, system, user, tools, execute, max_turns, max_sec):
  """Runs one role until it answers; returns its final text.

  rt: the controller's runtime (session, cfg, ledger, metrics, model_for,
  deadline_for). execute(name, args) -> str runs a tool call.
  """
  model = rt.model_for(role)
  deadline = rt.deadline_for(max_sec)
  messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
  waits, text, turns, nudged = iter(RETRY_WAITS), "", 0, False
  while True:
    left = deadline - time.monotonic()
    wrap = turns >= max_turns or left < 30 or rt.over_budget(role)
    if wrap and messages[-1] != WRAP_UP:
      messages.append(dict(WRAP_UP))
    timeout = WRAP_UP_SEC if wrap else max(left, 30)
    t0 = time.monotonic()
    try:
      reply = await asyncio.wait_for(client().chat.completions.create(
          model=model, messages=messages, tools=tools or None,
          tool_choice=("none" if wrap else "auto") if tools else None,
          reasoning_effort=effort_for(model, rt.cfg["reasoning_effort"]),
          max_completion_tokens=rt.cfg["max_output_tokens"]), timeout)
    except asyncio.TimeoutError:
      if wrap:
        return text
      turns = max_turns  # wrap up next
      continue
    except openai.APIError as exc:
      status = getattr(exc, "status_code", None)
      if status == 400 and CONTEXT_FULL.search(str(exc)) and shorten(messages):
        continue
      wait = next(waits, None)
      if wait is None or not (status is None or status in (408, 409, 429) or status >= 500):
        rt.metrics.emit("model_error", role=role, model=model, status=status, error=str(exc)[:300])
        return text
      await asyncio.sleep(min(wait, max(1, deadline - time.monotonic())))
      continue
    waits = iter(RETRY_WAITS)
    turns += 1
    u = reply.usage
    if u:
      det = getattr(u, "prompt_tokens_details", None)
      cache = getattr(det, "cached_tokens", 0) or 0
      cost = rt.ledger.add(role, model, u.prompt_tokens, u.completion_tokens, cache)
      rt.metrics.emit("model_call", role=role, model=model, input=u.prompt_tokens, cache=cache,
                      output=u.completion_tokens, cost_usd=cost,
                      seconds=round(time.monotonic() - t0, 1))
      if hasattr(rt.session, "usage"):
        await rt.session.usage(model, u.prompt_tokens, u.completion_tokens, cache)
    msg = reply.choices[0].message
    text = msg.content or text
    turn = msg.model_dump(exclude_none=True)
    if wrap or not msg.tool_calls:
      turn.pop("tool_calls", None)
      if msg.content:
        messages.append(turn)
      if wrap or msg.content or nudged:
        return text
      nudged = True
      messages.append({"role": "user", "content": "Continue, and finish with your answer."})
      continue
    messages.append(turn)
    for call in turn["tool_calls"]:
      fn = call["function"]
      try:
        args = json.loads(fn.get("arguments") or "{}")
        if not isinstance(args, dict):
          raise TypeError("not a JSON object")
        fn["arguments"] = json.dumps(args)
        result = await execute(fn["name"], args)
      except (TypeError, ValueError) as exc:
        fn["arguments"] = "{}"
        result = f"error: arguments are not a JSON object ({exc}); send the call again"
      messages.append({"role": "tool", "tool_call_id": call["id"], "content": clip(str(result))})
    left = deadline - time.monotonic()
    messages[-1]["content"] += f"\n[{max(0, int(left // 60))} min and {max(0, max_turns - turns)} turns left for this step]"
