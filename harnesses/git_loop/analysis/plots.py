#!/usr/bin/env python3
"""Figures for the git loop.

Usage:
  python harnesses/git_loop/analysis/plots.py --out FIGDIR [CELL_OR_METRICS ...]

A CELL is a runner cell folder (holding metrics.jsonl and cell.json); a bare
metrics.jsonl or serve.log also works. Writes:
  fig1_architecture.png  phases, roles, ratchet (needs no data)
  fig2_cost_by_role.png  list-price cost per role, stacked per cell
  fig3_score_by_cost.png internal score tuple (one panel per part) over the
                         cumulative cost, i.e. time weighted by step cost; main
                         as a step line, every candidate decision marked
Costs are list-price costs computed from token counts (data/prices.json);
a cell without prices is left out of fig 2 and 3 and named in the caption.
"""

import argparse
import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3]))
from harnesses.git_loop.metrics import read_jsonl  # noqa: E402

# reference categorical palette (dataviz skill), fixed order, one slot per role
ROLES = ("spec", "spec_review", "worker", "critic", "refiner", "judge")
ROLE_COLOR = dict(zip(ROLES, ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")))
SERIES = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647")
TEXT, TEXT2, GRID, SURFACE = "#191919", "#666666", "#e6e6e6", "#ffffff"
DPI = 200

plt.rcParams.update({
    "font.size": 9, "axes.edgecolor": TEXT2, "axes.labelcolor": TEXT, "xtick.color": TEXT2,
    "ytick.color": TEXT2, "text.color": TEXT, "axes.spines.top": False,
    "axes.spines.right": False, "figure.facecolor": SURFACE, "axes.facecolor": SURFACE})


def load(paths):
  cells = []
  for p in map(pathlib.Path, paths):
    if p.is_dir():
      meta = json.loads((p / "cell.json").read_text()) if (p / "cell.json").is_file() else {}
      ev = read_jsonl(p / "metrics.jsonl")
      name = meta.get("cell_id", p.name)
    else:
      ev, name = read_jsonl(p), p.parent.name
    cells.append({"name": name, "events": ev})
  return cells


def cost_events(ev):
  return [e for e in ev if e.get("event") == "model_call"]


def priced(ev):
  calls = cost_events(ev)
  return bool(calls) and all(e.get("cost_usd") is not None for e in calls)


# -- fig 1 ---------------------------------------------------------------------
def box(ax, x, y, w, h, title, sub, color):
  ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                              fc=SURFACE, ec=color, lw=1.6))
  ax.text(x + w / 2, y + h * 0.66, title, ha="center", va="center", fontsize=9, weight="bold")
  ax.text(x + w / 2, y + h * 0.3, sub, ha="center", va="center", fontsize=7, color=TEXT2,
          linespacing=1.3)


def arrow(ax, a, b, text="", rad=0.0):
  ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=10, lw=1.1, color=TEXT2,
                               connectionstyle=f"arc3,rad={rad}"))
  if text:
    ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.12, text, ha="center", fontsize=7, color=TEXT2)


def fig_architecture(out):
  fig, ax = plt.subplots(figsize=(10, 5.6))
  ax.set_xlim(0, 10)
  ax.set_ylim(0, 5.6)
  ax.axis("off")
  c = ROLE_COLOR
  # phases
  box(ax, 0.1, 4.3, 1.8, 0.9, "Spec", "ranked items (P1-P3)\nsaved one by one; Review", c["spec"])
  box(ax, 2.3, 4.3, 1.8, 0.9, "Eval", "ranked check scripts\neval.py generated, tagged", c["spec"])
  box(ax, 4.5, 4.3, 2.6, 0.9, "Loop (n iterations)", "stop: patience, budget, time", c["worker"])
  box(ax, 7.5, 4.3, 2.3, 0.9, "Refine + publish", "Refiner: 1 candidate\nmain -> deliverables", c["refiner"])
  arrow(ax, (1.9, 4.75), (2.3, 4.75))
  arrow(ax, (4.1, 4.75), (4.5, 4.75))
  arrow(ax, (7.1, 4.75), (7.5, 4.75))
  # one iteration
  ax.text(0.1, 3.75, "One iteration", fontsize=9, weight="bold")
  box(ax, 0.1, 2.3, 1.9, 1.1, "Critic", "writes attacks/\nagainst main's outputs", c["critic"])
  box(ax, 2.5, 2.3, 2.1, 1.1, "Workers 1..W", "own worktree of main\nwrite only solution/", c["worker"])
  box(ax, 5.1, 2.3, 2.2, 1.1, "Controller checks", "diff --quiet eval/v1 HEAD\n-- task.md spec.md eval.py",
      TEXT2)
  box(ax, 7.8, 2.3, 2.0, 1.1, "Score both", "candidate and main\nrun in task container", c["judge"])
  arrow(ax, (2.0, 2.85), (2.5, 2.85))
  arrow(ax, (4.6, 2.85), (5.1, 2.85))
  arrow(ax, (7.3, 2.85), (7.8, 2.85))
  box(ax, 5.3, 0.35, 2.2, 1.0, "main (ratchet)", "better tuple:\nmerge --ff-only", c["spec"])
  box(ax, 7.9, 0.35, 1.9, 1.0, "refs/attempts/<n>", "every other\ncandidate", TEXT2)
  arrow(ax, (8.5, 2.3), (6.6, 1.35), "better", rad=0.1)
  arrow(ax, (9.0, 2.3), (8.85, 1.35), "else")
  arrow(ax, (5.3, 0.85), (3.5, 2.3), "next iteration", rad=-0.25)
  ax.text(0.1, 1.45, "Score tuple, compared in order:", fontsize=8, weight="bold")
  ax.text(0.1, 0.35, "1  gate (all P1 checks pass; judge veto)\n2  agreement between independent solutions\n"
          "3  share of Critic attacks survived\n4  LLM judge, fixed rubric\n5  weighted share of checks passed (tie-break)", fontsize=8,
          linespacing=1.5, color=TEXT)
  ax.text(9.9, 5.45, "workspace: task.md spec.md spec.json eval.py tests/ solution/ attacks/ notes.md results.tsv",
          ha="right", fontsize=7, color=TEXT2)
  fig.savefig(out / "fig1_architecture.png", dpi=DPI, bbox_inches="tight")
  plt.close(fig)


# -- fig 2 ---------------------------------------------------------------------
def fig_cost_by_role(cells, out):
  cells = [c for c in cells if priced(c["events"])]
  fig, ax = plt.subplots(figsize=(8, 1.2 + 0.55 * max(1, len(cells))))
  for i, c in enumerate(cells):
    left = 0.0
    per = {}
    for e in cost_events(c["events"]):
      per[e["role"]] = per.get(e["role"], 0.0) + e["cost_usd"]
    total = sum(per.values())
    for r in ROLES:
      v = per.get(r, 0.0)
      if v <= 0:
        continue
      ax.barh(i, v, left=left, height=0.55, color=ROLE_COLOR[r], edgecolor=SURFACE, linewidth=2,
              label=r if i == 0 else None)
      if v / total > 0.08:
        ax.text(left + v / 2, i, f"{r}\n${v:.{2 if total >= 1 else 3}f}", ha="center", va="center", fontsize=7, color=TEXT)
      left += v
    ax.text(left + total * 0.01, i, f"${total:.{2 if total >= 1 else 3}f}", va="center", fontsize=8, color=TEXT)
  ax.set_yticks(range(len(cells)), [c["name"] for c in cells], fontsize=7)
  ax.invert_yaxis()
  ax.set_xlabel("list-price cost (USD), from token counts")
  ax.grid(axis="x", color=GRID, lw=0.8)
  ax.set_axisbelow(True)
  ax.set_title("Cost by role", loc="left", fontsize=10, weight="bold")
  handles = [plt.Rectangle((0, 0), 1, 1, color=ROLE_COLOR[r]) for r in ROLES]
  ax.legend(handles, ROLES, ncol=6, frameon=False, fontsize=7, loc="upper left",
            bbox_to_anchor=(0, -0.35 if len(cells) < 3 else -0.15))
  fig.savefig(out / "fig2_cost_by_role.png", dpi=DPI, bbox_inches="tight")
  plt.close(fig)


# -- fig 3 ---------------------------------------------------------------------
PARTS = ("gate", "agreement", "survived", "judge", "checks")
PART_RANGE = {"gate": (-1.15, 1.15), "agreement": (-0.05, 1.05), "survived": (-0.05, 1.05),
              "judge": (-0.4, 10.4), "checks": (-0.05, 1.05)}


def key_parts(k):
  """Score key as a dict; 4-element keys (before the checks tie-break) get checks n/a."""
  k = list(k or [])
  return {p: (k[i] if i < len(k) else None) for i, p in enumerate(PARTS)}


def fig_score_by_cost(cells, out):
  """Internal score tuple over cumulative list-price cost: time weighted by what each step cost."""
  cells = [c for c in cells if priced(c["events"])]
  fig, axes = plt.subplots(len(PARTS), 1, figsize=(8, 7.2), sharex=True)
  marker = {"accepted": ("o", True), "discarded": ("o", False), "invalid": ("x", True)}
  for i, c in enumerate(cells):
    color = SERIES[i % len(SERIES)]
    cum, cost_at = 0.0, []
    for e in c["events"]:
      if e.get("event") == "model_call":
        cum += e["cost_usd"]
      cost_at.append(cum)
    total = cum
    cands = [(cost_at[j], e) for j, e in enumerate(c["events"]) if e.get("event") == "candidate"]
    # main over cost: starts at the empty main, changes only where a candidate is accepted
    main_x, main_k = [0.0], [cands[0][1].get("main_before") if cands else [-1, 0, 0, 0, 0]]
    for x, e in cands:
      if e["decision"] == "accepted":
        main_x.append(x)
        main_k.append(e["key"])
    main_x.append(total)
    main_k.append(main_k[-1])
    for ax, part in zip(axes, PARTS):
      ys = [key_parts(k)[part] for k in main_k]
      pts = [(x, y) for x, y in zip(main_x, ys) if y is not None]
      if pts:
        ax.plot(*zip(*pts), color=color, lw=2, drawstyle="steps-post",
                label=(c["name"] if len(cells) > 1 else "main") if part == "gate" else None)
      for x, e in sorted(cands, key=lambda xe: xe[1]["decision"] == "accepted"):
        y = key_parts(e.get("key"))[part]
        if y is None:
          continue
        m, filled = marker.get(e["decision"], ("o", False))
        ax.scatter(x, y, s=40, marker=m, zorder=4 if filled else 3, linewidths=1.5,
                   facecolors=(color if filled else SURFACE) if m != "x" else color,
                   edgecolors=color if m != "x" else None)
    # elapsed minutes at each round's decision, so the cost axis can be read as time
    seen = set()
    for x, e in cands:
      if e.get("iteration") in seen:
        continue
      seen.add(e.get("iteration"))
      axes[0].annotate(("refine" if e.get('phase') == 'refine' else f"round {e.get('iteration', '')}") + f" · {e['t'] / 60:.0f} min",
                       (x, 1.15), xytext=(0, 4), textcoords="offset points", ha="center",
                       fontsize=6.5, color=TEXT2, annotation_clip=False)
  for ax, part in zip(axes, PARTS):
    ax.set_ylim(*PART_RANGE[part])
    ax.set_ylabel(part, rotation=0, ha="right", va="center")
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
  axes[0].set_yticks([-1, 0, 1])
  axes[3].set_yticks([0, 5, 10])
  axes[-1].set_xlabel("cumulative list-price cost (USD), from token counts")
  axes[0].set_title("Internal score over cost (time weighted by step cost)\n"
                    "line = main; candidates: filled = accepted, hollow = discarded, x = invalid; "
                    "labels: round · elapsed min",
                    loc="left", fontsize=9, weight="bold", pad=18)
  axes[0].legend(frameon=False, fontsize=7, loc="lower right")
  fig.align_ylabels(axes)
  fig.savefig(out / "fig3_score_by_cost.png", dpi=DPI, bbox_inches="tight")
  plt.close(fig)


def main():
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  ap.add_argument("inputs", nargs="*")
  ap.add_argument("--out", type=pathlib.Path, required=True)
  args = ap.parse_args()
  args.out.mkdir(parents=True, exist_ok=True)
  fig_architecture(args.out)
  cells = load(args.inputs)
  if cells:
    fig_cost_by_role(cells, args.out)
    fig_score_by_cost(cells, args.out)
    skipped = [c["name"] for c in cells if not priced(c["events"])]
    if skipped:
      print(f"no prices (left out of fig 2/3): {skipped}")
  print(f"wrote figures to {args.out}")


if __name__ == "__main__":
  main()
