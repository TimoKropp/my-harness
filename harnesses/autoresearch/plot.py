#!/usr/bin/env python3
"""Monitoring figure for an autoresearch run: val_score and cost over time.

Usage:
  uv run --with matplotlib python harnesses/autoresearch/plot.py RUN [--out fig.png]

RUN is a metrics.jsonl (serve side, <work root>/<run>/metrics.jsonl), a
serve.log (lines `AUTORESEARCH {json}`) or an eval run folder (all
**/agent/serve.log). The background shows the procedure step at each moment
(survey, rubric, summaries, decisions, inspect, edit, execute, insight, finalize, evaluate, decide); dashed lines mark
iteration starts with their time budget.
"""

import argparse
import json
import pathlib

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

PREFIX = "AUTORESEARCH "
STEP_COLORS = {"survey": "#b7d7e8", "rubric": "#d9d9d9", "summaries": "#9ecae1",
               "decisions": "#fdd0a2", "inspect": "#cfe2f3", "edit": "#fde9c4",
               "execute": "#e1d5f0", "insight": "#d4edd4", "finalize": "#ffcc80", "evaluate": "#f6cfcf",
               "decide": "#e8d8c8", "publish": "#bfbfbf"}


def load(path):
  path = pathlib.Path(path)
  files = sorted(path.glob("**/agent/serve.log")) if path.is_dir() else [path]
  events = []
  for f in files:
    for line in f.read_text(errors="replace").splitlines():
      if line.startswith(PREFIX):
        line = line[len(PREFIX):]
      if line.startswith("{"):
        try:
          events.append(json.loads(line))
        except ValueError:
          pass
  return events


def spans(events):
  """(start, end, step): the research steps from step events, the other phases as a whole."""
  marks, finalizing = [], False
  for e in events:
    if e["event"] == "phase":
      marks.append((e["t"], "inspect" if e["name"] == "research" else e["name"]))
    elif e["event"] == "step":
      marks.append((e["t"], "finalize" if finalizing else e["step"]))
    if e["event"] == "finalize":
      finalizing = True
      marks.append((e["t"], "finalize"))
    elif e["event"] == "phase":
      finalizing = False
  end = events[-1]["t"] if events else 0
  return [(t, marks[i + 1][0] if i + 1 < len(marks) else end, s) for i, (t, s) in enumerate(marks)]


def draw(events, out):
  minutes = lambda t: t / 60  # noqa: E731
  fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), sharex=True,
                                 gridspec_kw={"height_ratios": [3, 2]})
  for a, b, s in spans(events):
    for ax in (ax1, ax2):
      ax.axvspan(minutes(a), minutes(b), color=STEP_COLORS.get(s, "#ffffff"), lw=0, zorder=0)
  for e in events:
    if e["event"] == "budget":
      for ax in (ax1, ax2):
        ax.axvline(minutes(e["t"]), color="#555555", ls="--", lw=0.8, zorder=1)
      ax1.text(minutes(e["t"]), 0.98, f" it{e['iteration']}: {e['budget_sec'] / 60:.0f} min",
               fontsize=7, rotation=90, va="top", ha="left")
  evals = [e for e in events if e["event"] == "eval"]
  if evals:
    t = [minutes(e["t"]) for e in evals]
    ax1.step(t, [e["best"] for e in evals], where="post", color="#1f4e79", lw=2, label="best (main)",
             zorder=3)
    for e, x in zip(evals, t):
      ax1.scatter(x, e["val_score"], color="#2e7d32" if e["kept"] else "#c62828", zorder=4, s=40)
  ax1.set_ylim(0, 1.0)
  ax1.set_ylabel("val_score (rubric, 0-1)")
  ax1.set_title("autoresearch: score and cost over time")
  calls = [e for e in events if e["event"] == "model_call" and e.get("cost_total_usd") is not None]
  if calls:
    ax2.plot([minutes(e["t"]) for e in calls], [e["cost_total_usd"] for e in calls],
             color="#333333", lw=1.5, zorder=3)
  else:
    ax2.text(0.5, 0.5, "cost n/a (model without price)", transform=ax2.transAxes, ha="center")
  ax2.set_ylabel("cumulative cost (USD, list price)")
  ax2.set_xlabel("minutes since start")
  handles = [Patch(color=c, label=s) for s, c in STEP_COLORS.items()]
  handles += [plt.Line2D([], [], marker="o", ls="", color="#2e7d32", label="kept"),
              plt.Line2D([], [], marker="o", ls="", color="#c62828", label="discarded"),
              plt.Line2D([], [], color="#1f4e79", lw=2, label="best (main)")]
  fig.legend(handles=handles, loc="lower center", ncol=11, fontsize=8, frameon=False)
  fig.tight_layout(rect=(0, 0.05, 1, 1))
  fig.savefig(out, dpi=150)
  return out


def main():
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  ap.add_argument("run")
  ap.add_argument("--out", default="autoresearch_monitor.png")
  a = ap.parse_args()
  events = load(a.run)
  if not events:
    raise SystemExit(f"no AUTORESEARCH events in {a.run}")
  print(draw(events, a.out))


if __name__ == "__main__":
  main()
