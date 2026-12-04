#!/usr/bin/env python3
"""Trajectory of one git-loop run as a Markdown table.

Usage:
  python harnesses/git_loop/analysis/trajectory.py CELL_DIR|metrics.jsonl|serve.log

One row per candidate: phase, iteration, label, decision, score tuple
(gate, agreement, survived, judge), main's tuple before, minutes, cumulative
list-price cost. Then the phase timeline and the end state. n/a = not recorded.
"""

import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
from harnesses.git_loop.metrics import read_jsonl  # noqa: E402

NA = "n/a"


def fmt_cost(v):
  return NA if v is None or v == NA else f"${v:.3f}"


def table(events):
  lines = ["| phase | it | label | decision | tuple | main before | min | cost | note |",
           "|---|---:|---|---|---|---|---:|---:|---|"]
  for e in events:
    if e.get("event") != "candidate":
      continue
    lines.append(f"| {e.get('phase', NA)} | {e.get('iteration', NA)} | {e['label']} | {e['decision']} | "
                 f"{tuple(e['key'])} | {tuple(e.get('main_before', []))} | {e['t'] / 60:.0f} | "
                 f"{fmt_cost(e.get('cost_total_usd'))} | {e.get('reason') or ''} |")
  return "\n".join(lines)


def timeline(events):
  out, last = [], None
  for e in events:
    ph = e.get("phase")
    if ph and ph != last:
      out.append(f"- {e['t'] / 60:.0f} min: phase {ph}")
      last = ph
    if e.get("event") in ("loop_stop", "error", "publish", "spec_fallback", "eval_fallback"):
      detail = {k: v for k, v in e.items() if k in ("reason", "error", "files", "deliverables")}
      out.append(f"- {e['t'] / 60:.0f} min: {e['event']} {detail}")
  return "\n".join(out)


def main():
  if len(sys.argv) != 2:
    sys.exit(__doc__)
  p = pathlib.Path(sys.argv[1])
  events = read_jsonl(p / "metrics.jsonl" if p.is_dir() else p)
  end = next((e for e in reversed(events) if e.get("event") == "run_end"), {})
  print(f"# Trajectory {p.name}\n")
  print(table(events) + "\n")
  print("## Timeline\n\n" + timeline(events) + "\n")
  print("## End\n")
  print(f"- final tuple: {tuple(end['key']) if end.get('key') else NA}")
  print(f"- attempts kept: {end.get('attempts', NA)}; error: {end.get('error') or 'none'}")
  print(f"- list-price cost: {fmt_cost(end.get('cost_total_usd'))}; minutes: "
        f"{end['seconds'] / 60:.0f}" if end.get("seconds") else "- minutes: n/a")


if __name__ == "__main__":
  main()
