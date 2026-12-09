"""Default opencode (PLE dev leaderboard) vs. our opencode extension, Gemini 4 Hydrogen, full dev set.

Usage: opencode_default_vs_ext.py PLE_RUN_DIR [PLE_RUN_DIR ...]

Our scores: the 10 tasks in runs/hydrogen_dev_scores.csv (Carbon judge) plus every
measured task in the given kit run directories (results.json, Carbon judge). A task
in a run directory replaces the same task from the CSV. Cost per task from the
token counts at the Hydrogen list price (same as the kit's ledger).

Default opencode: the published dev leaderboard row (29 tasks, mean of 3 runs,
Opus 5.5 judge). Only totals are published, no per-task values.

Writes runs/opencode_full_dev.csv and runs/charts/opencode_default_vs_ext.png.
"""
from __future__ import annotations

import csv
import json
import os
import statistics
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.dirname(HERE)
DEV_SET = os.path.expanduser("~/ple/eval/dev_set.yaml")
PRICE = (1.5e-6, 7.5e-8, 7.5e-6)  # Hydrogen: input, cached input, output per token
DEFAULT = {"score": 0.501, "cost": 3.64, "minutes": 32}  # leaderboard, opencode + Hydrogen
N_DEV = 29
# Zero scores whose cause is the harness, not the engineering (from the run logs).
NOTES = {
    "division-26-specifications": "no submission",
    "data-hall-mep-routing": "hard clashes",
    "data-hall-mep-routing-offset": "hard clashes",
}
C_DEF, C_OURS = "#8a94a6", "#d4a017"
DOMAIN_COLORS = {"Civil": "#2896af", "Electrical": "#dca31c", "Mechanical": "#991753", "Structural": "#00644b"}


def dev_tasks() -> dict[str, str]:
  """Task id -> short domain, from the kit's dev_set.yaml."""
  out, tid = {}, None
  for line in open(DEV_SET, encoding="utf-8"):
    s = line.strip()
    if s.startswith("- id:"):
      tid = s.split(":", 1)[1].strip()
    elif s.startswith("domain:") and tid:
      out[tid] = s.split(":", 1)[1].strip().split()[0]
  return out


def load(run_dirs: list[str]) -> dict[str, dict]:
  rows = {}
  for r in csv.DictReader(open(os.path.join(RUNS, "hydrogen_dev_scores.csv"), encoding="utf-8")):
    if r["task"] == "pre-application-capacity-response":
      continue  # its image never built there; rerun in the full-dev runs
    rows[r["task"]] = {"score": float(r["score_judge_carbon"]), "cost": float(r["cost_usd"]),
                       "minutes": float(r["minutes"]), "source": r["run_id"]}
  for d in run_dirs:
    res = json.load(open(os.path.join(d, "results.json"), encoding="utf-8"))
    for t in res["tasks"]:
      if not t.get("measured"):
        continue
      tok = t.get("tokens") or {}
      inp, cache, out = tok.get("input", 0), tok.get("cache", 0), tok.get("output", 0)
      cost = (inp - cache) * PRICE[0] + cache * PRICE[1] + out * PRICE[2]
      rows[t["id"]] = {"score": t["score"], "cost": round(cost, 2),
                       "minutes": round(t["seconds"] / 60), "source": os.path.basename(d.rstrip("/"))}
  return rows


def main() -> None:
  domains = dev_tasks()
  rows = load(sys.argv[1:])
  for tid, r in rows.items():
    r["domain"] = domains.get(tid, "?")
  missing = sorted(set(domains) - set(rows))
  with open(os.path.join(RUNS, "opencode_full_dev.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["task", "domain", "score_judge_carbon", "cost_usd", "minutes", "source"])
    for tid in sorted(rows):
      r = rows[tid]
      w.writerow([tid, r["domain"], r["score"], r["cost"], r["minutes"], r["source"]])

  n = len(rows)
  # Tasks not run count 0 in the score (as on the leaderboard); cost/time over tasks run.
  ours = {
      "score": sum(r["score"] for r in rows.values()) / N_DEV,
      "cost": sum(r["cost"] for r in rows.values()) / n,
      "minutes": sum(r["minutes"] for r in rows.values()) / n,
  }
  ours["spd"] = ours["score"] / ours["cost"]
  all_scores = [rows[t]["score"] if t in rows else 0.0 for t in domains]
  ci = 1.96 * statistics.stdev(all_scores) / len(all_scores) ** 0.5  # 95% interval of our mean
  dflt = {**DEFAULT, "spd": DEFAULT["score"] / DEFAULT["cost"]}

  fig = plt.figure(figsize=(15, 8.6))
  gs = fig.add_gridspec(2, 4, height_ratios=[1, 1.35], hspace=0.42, wspace=0.38)
  kpis = [("score", "Mean score (29 tasks)", "{:.3f}"), ("cost", "Cost per task (US$)", "${:.2f}"),
          ("minutes", "Runtime per task (min)", "{:.0f}"), ("spd", "Score per US$", "{:.3f}")]
  for i, (k, title, fmt) in enumerate(kpis):
    ax = fig.add_subplot(gs[0, i])
    vals = [dflt[k], ours[k]]
    bars = ax.bar(["default\nopencode", "our\nextension"], vals, color=[C_DEF, C_OURS], width=0.6)
    err = [0, ci if k == "score" else 0]
    if k == "score":
      ax.errorbar(1, ours[k], yerr=ci, color="k", capsize=6, lw=1.2)
      ax.text(1.36, ours[k] + ci, f"95% CI\n{ours[k] - ci:.2f}-{ours[k] + ci:.2f}", fontsize=8, va="top", color="#333")
    for b, v, e in zip(bars, vals, err):
      ax.text(b.get_x() + b.get_width() / 2, v + e, fmt.format(v), ha="center", va="bottom", fontsize=11, fontweight="bold")
    delta = (ours[k] / dflt[k] - 1) * 100
    ax.set_title(f"{title}\n{delta:+.0f}% vs. default", fontsize=11)
    ax.set_ylim(0, max(v + e for v, e in zip(vals, err)) * 1.25)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="y", labelsize=9)

  ax = fig.add_subplot(gs[1, :3])
  order = sorted(rows, key=lambda t: -rows[t]["score"]) + missing
  xs = range(len(order))
  ax.bar(xs, [rows[t]["score"] if t in rows else 0 for t in order],
         color=[DOMAIN_COLORS.get(rows[t]["domain"], "#ccc") if t in rows else "#eee" for t in order])
  for x, t in zip(xs, order):
    if t not in rows:
      ax.text(x, 0.02, "not run", rotation=90, ha="center", va="bottom", fontsize=7, color="#888")
    elif t in NOTES:
      ax.text(x, 0.02, NOTES[t], rotation=90, ha="center", va="bottom", fontsize=7, color="#991753")
  ax.axhline(dflt["score"], color=C_DEF, ls="--", lw=1.6)
  ax.axhline(ours["score"], color=C_OURS, ls="-", lw=1.6)
  ax.text(len(order) - 0.4, dflt["score"] + 0.015, f"default opencode mean {dflt['score']:.3f}", ha="right", fontsize=9, color="#555")
  ax.text(len(order) - 0.4, ours["score"] - 0.045, f"our mean {ours['score']:.3f}", ha="right", fontsize=9, color="#8a6500")
  ax.set_xticks(list(xs))
  ax.set_xticklabels(order, rotation=60, ha="right", fontsize=8)
  ax.set_xlim(-0.6, len(order) - 0.4)
  ax.set_ylim(0, 1.05)
  ax.set_ylabel("score (our extension)")
  ax.set_title("Our extension per task (default opencode: only the mean is published)", fontsize=11)
  ax.spines[["top", "right"]].set_visible(False)
  for dom, c in DOMAIN_COLORS.items():
    ax.bar([0], [0], color=c, label=dom)
  ax.legend(loc="upper right", fontsize=8, frameon=False, ncol=4, bbox_to_anchor=(1, 0.93))

  ax = fig.add_subplot(gs[1, 3])
  for t, r in rows.items():
    ax.scatter(r["cost"], r["score"], s=28, color=DOMAIN_COLORS.get(r["domain"], "#ccc"), alpha=0.75, lw=0)
  ax.scatter(dflt["cost"], dflt["score"], s=160, marker="D", color=C_DEF, edgecolor="k", zorder=5, label="default opencode")
  ax.scatter(ours["cost"], ours["score"], s=240, marker="*", color=C_OURS, edgecolor="k", zorder=5, label="our extension")
  ax.set_xlabel("cost per task (US$)")
  ax.set_ylabel("score")
  ax.set_ylim(-0.03, 1.05)
  ax.set_title("Score vs. cost (dots: our tasks)", fontsize=11)
  ax.legend(fontsize=8, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
  ax.spines[["top", "right"]].set_visible(False)

  fig.suptitle(f"opencode + Gemini 4 Hydrogen on the PLE dev set: default vs. our extension ({n}/{N_DEV} tasks run)",
               fontsize=14, fontweight="bold")
  fig.text(0.5, -0.14,
           "Default: PLE dev leaderboard, mean of 3 runs, judge Claude Opus 5.5. Ours: 1 run per task, judge Gemini 4 Carbon "
           "(Opus quota unavailable). Cost at Hydrogen list price incl. cached reads. Tasks not run count 0.",
           ha="center", fontsize=8.5, color="#555")
  out = os.path.join(HERE, "opencode_default_vs_ext.png")
  fig.savefig(out, dpi=150, bbox_inches="tight")
  print(f"ours: {ours}  default: {dflt}  tasks: {n}, missing: {missing}\n-> {out}")


if __name__ == "__main__":
  main()
