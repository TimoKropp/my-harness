#!/usr/bin/env python3
"""Figures for the git loop.

Usage:
  python harnesses/git_loop/analysis/plots.py --out FIGDIR [CELL_OR_METRICS ...]

A CELL is a runner cell folder (holding metrics.jsonl and cell.json); a bare
metrics.jsonl or serve.log also works. Writes:
  fig1_architecture.png  phases, roles, ratchet (needs no data)
  fig2_cost_by_role.png  list-price cost per role, stacked per cell
  fig3_score_by_cost.png internal score (progress, then one panel per part)
                         over the cumulative cost, i.e. time weighted by step
                         cost; main as a step line, every candidate decision
                         marked, worker test runs (try events) on the checks panel
  fig4_failure_breakdown.png  every scored candidate per run by outcome
                         (accepted, not better, crashed, gate failed, vetoed, ...)
                         and the Critic rounds without attacks
An input may be given as LABEL=PATH to name the run in fig 2-4. Round labels in
fig 3 are drawn for a single run only; --only picks figures.
Costs are list-price costs computed from token counts (data/prices.json);
a cell without prices is left out of fig 2 and 3 and named in the caption.
"""

import argparse
import functools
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
  """Each input is PATH or LABEL=PATH (the label names the run in the figures)."""
  cells = []
  for arg in paths:
    label, _, rest = arg.partition("=") if "=" in arg else ("", "", arg)
    p = pathlib.Path(rest)
    if p.is_dir():
      meta = json.loads((p / "cell.json").read_text()) if (p / "cell.json").is_file() else {}
      ev = read_jsonl(p / "metrics.jsonl")
      name = meta.get("cell_id", p.name)
    else:
      ev, name = read_jsonl(p), p.parent.name
    cells.append({"name": label or name, "events": ev})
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
PART_RANGE = {"progress": (-0.05, 1.05), "gate": (-1.15, 1.15), "agreement": (-0.05, 1.05),
              "survived": (-0.05, 1.05), "judge": (-0.4, 10.4), "checks": (-0.05, 1.05)}
NEUTRAL = "#8a8a8a"


def key_parts(k):
  """Lexicographic key as a dict; 4-element keys (before the checks tie-break) get checks n/a."""
  k = list(k or [])
  return {p: (k[i] if i < len(k) else None) for i, p in enumerate(PARTS)}


@functools.lru_cache(maxsize=1)
def default_scheme():
  from harnesses.git_loop import config as config_mod, score as score_mod
  return score_mod.Scheme(config_mod.load({}))


def parts_of(score, key=None):
  """Score dict (or an old lexicographic key) -> parts incl. progress; progress is recomputed
  with the default weights when the run did not log it (marked by 'recomputed')."""
  d = dict(score) if score else key_parts(key)
  if d.get("progress") is None and d.get("gate") is not None:
    from harnesses.git_loop import score as score_mod
    sc = score_mod.Score(**{p: (d.get(p) or 0) for p in PARTS})
    d["progress"], d["recomputed"] = default_scheme().progress(sc), True
  return d


def fig_score_by_cost(cells, out):
  """Internal score over cumulative list-price cost: time weighted by what each step cost."""
  cells = [c for c in cells if priced(c["events"])]
  panels = ("progress",) + PARTS
  fig, axes = plt.subplots(len(panels), 1, figsize=(8, 8.4), sharex=True)
  marker = {"accepted": ("o", True), "discarded": ("o", False), "invalid": ("x", True)}
  recomputed = False
  for i, c in enumerate(cells):
    color = SERIES[i % len(SERIES)]
    cum, cost_at = 0.0, []
    for e in c["events"]:
      if e.get("event") == "model_call":
        cum += e["cost_usd"]
      cost_at.append(cum)
    total = cum
    cands = [(cost_at[j], e, parts_of(e.get("score"), e.get("key")))
             for j, e in enumerate(c["events"]) if e.get("event") == "candidate"]
    tries = [(cost_at[j], e) for j, e in enumerate(c["events"]) if e.get("event") == "try"]
    first = cands[0][1] if cands else {}
    start = parts_of(first.get("main_before_score"), first.get("main_before") or [-1, 0, 0, 0, 0])
    # main over cost: starts at the empty main, changes only where a candidate is accepted
    main_x, main_p = [0.0], [start]
    for x, e, p in cands:
      if e["decision"] == "accepted":
        main_x.append(x)
        main_p.append(p)
    main_x.append(total)
    main_p.append(main_p[-1])
    recomputed |= any(p.get("recomputed") for _, _, p in cands)
    for ax, part in zip(axes, panels):
      pts = [(x, p.get(part)) for x, p in zip(main_x, main_p) if p.get(part) is not None]
      if pts:
        ax.plot(*zip(*pts), color=color, lw=2, drawstyle="steps-post",
                label=(c["name"] if len(cells) > 1 else "main") if part == "progress" else None)
      if part == "checks" and tries:
        ax.scatter([x for x, _ in tries], [e["checks"] for _, e in tries], s=12, color=NEUTRAL,
                   zorder=2, linewidths=0, label="worker test runs (run_candidate)")
      for x, e, p in sorted(cands, key=lambda xe: xe[1]["decision"] == "accepted"):
        y = p.get(part)
        if y is None:
          continue
        m, filled = marker.get(e["decision"], ("o", False))
        ax.scatter(x, y, s=40, marker=m, zorder=4 if filled else 3, linewidths=1.5,
                   facecolors=(color if filled else SURFACE) if m != "x" else color,
                   edgecolors=color if m != "x" else None)
    # elapsed minutes at each round's decision, so the cost axis can be read as time
    seen = set() if len(cells) == 1 else {e.get("iteration") for _, e, _ in cands}
    for x, e, _ in cands:
      if e.get("iteration") in seen:
        continue
      seen.add(e.get("iteration"))
      axes[0].annotate(("refine" if e.get("phase") == "refine" else f"round {e.get('iteration', '')}")
                       + f" · {e['t'] / 60:.0f} min", (x, 1.05), xytext=(0, 4),
                       textcoords="offset points", ha="center", fontsize=6.5, color=TEXT2,
                       annotation_clip=False)
  for ax, part in zip(axes, panels):
    ax.set_ylim(*PART_RANGE[part])
    label = "progress\n(recomputed)" if part == "progress" and recomputed else part
    ax.set_ylabel(label, rotation=0, ha="right", va="center")
    ax.grid(color=GRID, lw=0.8)
    ax.set_axisbelow(True)
  axes[panels.index("gate")].set_yticks([-1, 0, 1])
  axes[panels.index("judge")].set_yticks([0, 5, 10])
  axes[-1].set_xlabel("cumulative list-price cost (USD), from token counts")
  axes[0].set_title("Internal score over cost (time weighted by step cost)\n"
                    "line = main; candidates: filled = accepted, hollow = discarded, x = invalid; "
                    "labels: round · elapsed min",
                    loc="left", fontsize=9, weight="bold", pad=18)
  axes[0].legend(frameon=False, fontsize=7, loc="lower right")
  if any(h.get_label().startswith("worker") for h in axes[-1].collections):
    axes[-1].legend(frameon=False, fontsize=7, loc="lower right")
  if recomputed:
    w = default_scheme().weights
    fig.text(0.01, -0.01, "progress recomputed from the logged parts with the current default weights: "
             + ", ".join(f"{k} {v:.2f}" for k, v in w.items()) + " (judge/10)",
             fontsize=6.5, color=TEXT2)
  fig.align_ylabels(axes)
  fig.savefig(out / "fig3_score_by_cost.png", dpi=DPI, bbox_inches="tight")
  plt.close(fig)


# -- fig 4 ---------------------------------------------------------------------
OUTCOMES = (  # (key, legend text), in fixed palette order
    ("accepted", "accepted, main improved"),
    ("not_better", "valid, not better than main"),
    ("crashed", "run.py crashed"),
    ("gate_failed", "failed the gate"),
    ("vetoed_unparsed", "vetoed: judge reply empty (budget cut)"),
    ("vetoed", "vetoed: judge below threshold"),
    ("accepted_judge0", "accepted although judge scored 0"),
    ("invalid", "invalid (frozen files changed)"),
)
OUTCOME_COLOR = dict(zip((k for k, _ in OUTCOMES), SERIES))


def classify(ev):
  """Outcome per candidate, from the candidate events (no guessing beyond the logged fields)."""
  unparsed = {(e.get("iteration"), e.get("label")) for e in ev if e.get("event") == "judge_unparsed"}
  out = []
  for e in ev:
    if e.get("event") != "candidate":
      continue
    k = list(e.get("key") or [])
    gate = k[0] if k else 0
    judge = k[3] if len(k) > 3 else None
    if e.get("decision") == "invalid":
      o = "invalid"
    elif str(e.get("reason", "")).startswith("judge veto"):
      o = "vetoed_unparsed" if (e.get("iteration"), e.get("label")) in unparsed else "vetoed"
    elif e.get("run_exit") not in (0, None):
      o = "crashed"
    elif gate <= 0:
      o = "gate_failed"
    elif e.get("decision") == "accepted":
      o = "accepted_judge0" if judge == 0 else "accepted"
    else:
      o = "not_better"
    out.append(o)
  return out


def fig_failure_breakdown(cells, out):
  """Every scored candidate per run, by outcome; plus Critic rounds without attacks."""
  rows = [(c["name"], classify(c["events"]),
           [e for e in c["events"] if e.get("event") == "critic"]) for c in cells]
  rows = [r for r in rows if r[1]]
  used = [k for k, _ in OUTCOMES if any(k in r[1] for r in rows)]
  fig, ax = plt.subplots(figsize=(8, 1.6 + 0.6 * len(rows)))
  for i, (name, outs, critics) in enumerate(rows):
    left = 0
    for k in used:
      n = outs.count(k)
      if not n:
        continue
      ax.barh(i, n, left=left, height=0.55, color=OUTCOME_COLOR[k], edgecolor=SURFACE, linewidth=2)
      ax.text(left + n / 2, i, str(n), ha="center", va="center", fontsize=8, color=TEXT)
      left += n
    empty = sum(1 for e in critics if not e.get("attacks"))
    note = f"{len(outs)} candidates"
    if critics:
      note += f"; Critic: {empty} of {len(critics)} rounds without attacks"
    ax.text(left + 0.15, i, note, va="center", fontsize=7.5, color=TEXT2)
  ax.set_yticks(range(len(rows)), [r[0] for r in rows], fontsize=8)
  ax.invert_yaxis()
  most = max(len(r[1]) for r in rows)
  ax.set_xlim(0, most + 6)
  ax.set_xticks(range(0, most + 1, 2))
  ax.set_xlabel("scored candidates")
  ax.grid(axis="x", color=GRID, lw=0.8)
  ax.set_axisbelow(True)
  ax.set_title("Candidate outcomes per run", loc="left", fontsize=10, weight="bold",
               pad=14 + 11 * ((len(used) + 2) // 3))
  label = dict(OUTCOMES)
  handles = [plt.Rectangle((0, 0), 1, 1, color=OUTCOME_COLOR[k]) for k in used]
  ax.legend(handles, [label[k] for k in used], ncol=3, frameon=False, fontsize=7,
            loc="lower left", bbox_to_anchor=(0, 1.0), borderaxespad=0.3)
  fig.savefig(out / "fig4_failure_breakdown.png", dpi=DPI, bbox_inches="tight")
  plt.close(fig)


def main():
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  ap.add_argument("inputs", nargs="*")
  ap.add_argument("--out", type=pathlib.Path, required=True)
  ap.add_argument("--only", action="append", choices=("fig1", "fig2", "fig3", "fig4"),
                  help="write only these figures (e.g. fig 3 for one run, fig 4 for several)")
  args = ap.parse_args()
  args.out.mkdir(parents=True, exist_ok=True)
  want = set(args.only or ("fig1", "fig2", "fig3", "fig4"))
  if "fig1" in want:
    fig_architecture(args.out)
  cells = load(args.inputs)
  if cells:
    if "fig2" in want:
      fig_cost_by_role(cells, args.out)
    if "fig3" in want:
      fig_score_by_cost(cells, args.out)
    if "fig4" in want:
      fig_failure_breakdown(cells, args.out)
    skipped = [c["name"] for c in cells if not priced(c["events"])]
    if skipped:
      print(f"no prices (left out of fig 2/3): {skipped}")
  print(f"wrote figures to {args.out}")


if __name__ == "__main__":
  main()
