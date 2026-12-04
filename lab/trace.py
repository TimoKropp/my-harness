"""Trace events, one JSON object per line.

Each event: time, task, discipline, experiment, role, event, category, details.
The tracer writes to a file (trace.jsonl) and to stdout prefixed with
`TRACE ` so that a local eval run keeps it in agent/serve.log.

Wörtliche Ausschnitte aus Projektdateien kommen nur mit LAB_TRACE_EXCERPTS=1
in die Traces (rules.md: keine Inhalte von Test-Tasks loggen).
"""

import contextvars
import datetime
import json
import os
import pathlib
import sys

EVENT_TYPES = (
    "experiment_start", "experiment_end", "tool_call", "gate_reject",
    "check_fail", "check_pass", "check_warn", "conflict", "budget_forecast",
    "budget_would_abort", "verifier_gap", "replan", "timeout", "model_call",
    "task_start", "task_end", "error",
)
CATEGORIES = (
    "source_not_found", "dimension_mismatch", "out_of_range",
    "independent_mismatch", "norm_edition_conflict", "unverified_input",
    "calc_error", "table_lookup_out_of_range", "lookup_rule_missing",
    "incompatible_aggregation", "schedule_cycle", "verifier_gap_missing_part",
    "verifier_gap_wrong_value", "verifier_gap_format", "timeout",
)
# check name -> failure category
CHECK_CATEGORY = {
    "source_check": "source_not_found",
    "dimension_check": "dimension_mismatch",
    "range_check": "out_of_range",
    "roundtrip_check": "calc_error",
    "independent_check": "independent_mismatch",
    "norm_consistency": "norm_edition_conflict",
    "lookup_rule": "lookup_rule_missing",
}
NA = "n/a"

# who is acting: set per experiment / role, inherited by asyncio tasks
CONTEXT = contextvars.ContextVar(
    "lab_context",
    default={"experiment": NA, "role": NA, "discipline": NA},
)


def set_context(**kw):
  """Sets who is acting; returns a token for CONTEXT.reset()."""
  return CONTEXT.set({**CONTEXT.get(), **kw})


def excerpts_allowed():
  return os.environ.get("LAB_TRACE_EXCERPTS") == "1"


def excerpt(text, n=160):
  if not excerpts_allowed() or text is None:
    return NA
  text = " ".join(str(text).split())
  return text if len(text) <= n else text[: n - 1] + "…"


class Tracer:
  """Appends trace events; never raises into the harness."""

  def __init__(self, task=NA, path=None, echo=True):
    self.task = task
    self.path = pathlib.Path(path) if path else None
    self.echo = echo
    self.events = []
    if self.path:
      self.path.parent.mkdir(parents=True, exist_ok=True)

  def emit(self, event, category=None, **details):
    if event not in EVENT_TYPES:
      details["unknown_event_type"] = event
    if category is not None and category not in CATEGORIES:
      details["unknown_category"] = category
      category = None
    ctx = CONTEXT.get()
    rec = {
        "time": datetime.datetime.now(datetime.timezone.utc).isoformat(
            timespec="milliseconds"),
        "task": self.task,
        "discipline": ctx.get("discipline", NA),
        "experiment": ctx.get("experiment", NA),
        "role": ctx.get("role", NA),
        "event": event,
        "category": category,
        "details": details,
    }
    self.events.append(rec)
    try:
      line = json.dumps(rec, default=str, ensure_ascii=False)
      if self.path:
        with self.path.open("a") as f:
          f.write(line + "\n")
      if self.echo:
        print("TRACE " + line, file=sys.stdout, flush=True)
    except Exception:  # tracing must never break the run
      pass
    return rec


NULL = Tracer(echo=False)
