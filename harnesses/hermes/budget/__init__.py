"""Cost and time stop for hermes (a hermes plugin; settings come from serve.py).

Every model call, the agent's own (`post_api_request`, subagents included,
since they run in the same process) and hermes's side calls such as the
compressor's summary (`post_auxiliary_call`), is priced at list prices and
added up. Elapsed time counts from `BUDGET_T0` (set by serve.py at start).

- Soft limit (`BUDGET_SOFT_USD` or `BUDGET_SOFT_SEC`): every tool result gets
  a note telling the model to finish the deliverables and answer.
- Hard limit (`BUDGET_HARD_USD` or `BUDGET_HARD_SEC`): every tool call is
  blocked with a message to give the final answer now. serve.py kills hermes
  if it is still running `BUDGET_KILL_GRACE_SEC` after this.

The running totals are written to `$HERMES_HOME/budget.json` after each call
for serve.py (usage report if hermes is killed, watchdog). A limit of 0 is off;
an unpriced model (`BUDGET_PRICES` empty) stops on time only.
"""

from __future__ import annotations

import json
import os
import pathlib
import threading
import time


def _num(name: str) -> float:
  try:
    return float(os.environ.get(name) or 0)
  except ValueError:
    return 0.0


T0 = _num("BUDGET_T0") or time.time()
SOFT_USD, HARD_USD = _num("BUDGET_SOFT_USD"), _num("BUDGET_HARD_USD")
SOFT_SEC, HARD_SEC = _num("BUDGET_SOFT_SEC"), _num("BUDGET_HARD_SEC")
# USD per token: uncached input, cached input, output (reasoning counts as output)
try:
  PRICES = tuple(float(x) for x in os.environ.get("BUDGET_PRICES", "").split(","))
  assert len(PRICES) == 3
except (ValueError, AssertionError):
  PRICES = None
STATE = pathlib.Path(os.environ.get("HERMES_HOME", ".")) / "budget.json"

SOFT_NOTE = (
    "\n\n<budget>{why}. Stop exploring and verifying: write or complete the"
    " deliverables now with what you have, then give your final answer. Tools"
    " are switched off at {hard}.</budget>"
)
HARD_NOTE = (
    "Budget exhausted ({why}); tools are switched off. Do not call any more"
    " tools. Give your final answer now: say which deliverables you wrote and"
    " what is unfinished."
)

_lock = threading.Lock()
_total = {
    "calls": 0, "aux_calls": 0, "input": 0, "cache_read": 0, "cache_write": 0,
    "output": 0, "usd": 0.0, "elapsed_sec": 0.0, "stage": "ok", "soft_at": None,
    "hard_at": None, "blocked_tools": 0,
}


def _stage() -> tuple[str, str]:
  """Returns ("ok" | "soft" | "hard", the reason) for the current totals."""
  usd, sec = _total["usd"], time.time() - T0
  for stage, lim_usd, lim_sec in (("hard", HARD_USD, HARD_SEC), ("soft", SOFT_USD, SOFT_SEC)):
    if lim_usd and PRICES and usd >= lim_usd:
      return stage, f"${usd:.2f} spent of the ${HARD_USD:.2f} cost limit"
    if lim_sec and sec >= lim_sec:
      return stage, f"{sec / 60:.0f} min used of the {HARD_SEC / 60:.0f} min time limit"
  return "ok", ""


def _hard_text() -> str:
  parts = []
  if HARD_USD and PRICES:
    parts.append(f"${HARD_USD:.2f}")
  if HARD_SEC:
    parts.append(f"{HARD_SEC / 60:.0f} min")
  return " or ".join(parts) or "the limit"


def _update() -> tuple[str, str]:
  """Refreshes stage and elapsed time, writes the state file; caller holds the lock."""
  stage, why = _stage()
  now = round(time.time() - T0, 1)
  _total["elapsed_sec"] = now
  if stage != "ok" and _total["soft_at"] is None:
    _total["soft_at"] = {"sec": now, "usd": round(_total["usd"], 4)}
  if stage == "hard" and _total["hard_at"] is None:
    _total["hard_at"] = {"sec": now, "usd": round(_total["usd"], 4)}
  _total["stage"] = stage
  tmp = STATE.with_suffix(".tmp")
  tmp.write_text(json.dumps(_total))
  tmp.replace(STATE)
  return stage, why


def _add(usage, aux: bool) -> None:
  if not isinstance(usage, dict):
    usage = {}
  n = {k: int(usage.get(f"{k}_tokens") or 0) for k in ("input", "cache_read", "cache_write", "output")}
  with _lock:
    _total["aux_calls" if aux else "calls"] += 1
    for k, v in n.items():
      _total[k] += v
    if PRICES:
      _total["usd"] += ((n["input"] + n["cache_write"]) * PRICES[0]
                        + n["cache_read"] * PRICES[1] + n["output"] * PRICES[2])
    _update()


def on_api(usage=None, **_):
  _add(usage, aux=False)


def on_aux(usage=None, **_):
  _add(usage, aux=True)


def on_tool_result(result=None, **_):
  with _lock:
    stage, why = _update()
  if stage == "soft" and isinstance(result, str):
    return result + SOFT_NOTE.format(why=why, hard=_hard_text())
  return None


def on_pre_tool(**_):
  with _lock:
    stage, why = _stage()
    if stage == "hard":
      _total["blocked_tools"] += 1
    _update()
  if stage != "hard":
    return None
  return {"action": "block", "message": HARD_NOTE.format(why=why)}


def register(ctx):
  ctx.register_hook("post_api_request", on_api)
  ctx.register_hook("post_auxiliary_call", on_aux)
  ctx.register_hook("transform_tool_result", on_tool_result)
  ctx.register_hook("pre_tool_call", on_pre_tool)
