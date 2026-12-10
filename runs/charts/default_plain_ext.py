"""Published default opencode (PLE dev leaderboard) vs. our plain opencode run vs. our extension.

All three use opencode with Gemini 4 Hydrogen on the 29 dev tasks. Our two runs come from their
artifacts manifests (score per task as claimed; cost and runtime from each trial's budget line,
Hydrogen list price incl. cached reads). As on the leaderboard, a task without a score counts 0 in
the mean score; cost and runtime are means over the tasks that ran. The leaderboard row is the mean
of 3 runs judged by Claude Opus 5.5; our runs are 1 run each judged by Gemini 4 Carbon.

The bars and large markers compare our two runs on the tasks BOTH runs scored (27): score and cost
over the same tasks, so score per US$ is a ratio of like with like. (A score over 29 tasks with the two
unbuilt tasks as 0, divided by the cost of the 27 that ran, would understate plain opencode: 0.170.)
The entry's own 29-task figures are in the footnote.

Usage: default_plain_ext.py [ext_manifest] [plain_manifest]
Writes runs/charts/default_plain_ext.png.
"""
from __future__ import annotations

import glob
import json
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

plt.rcParams["text.parse_math"] = False
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RUNS = os.path.expanduser("~/ple/runs")
N_DEV = 29
DEFAULT = {"score": 0.501, "cost": 3.64, "minutes": 32}  # leaderboard, opencode + Hydrogen
BUDGET_RE = re.compile(r"budget: (\{.*\})")
COLORS = {"published OpenCode\nharness (leaderboard)": "#8a94a6", "baseline wrapper\n(our run)": "#991753",
          "our harness": "#0abbf0"}


def run_stats(manifest: str, only: set | None = None) -> dict:
  tasks = json.load(open(manifest, encoding="utf-8"))["tasks"]
  rows = []
  for task, c in tasks.items():
    if only is not None and task not in only:
      continue
    hits = sorted(glob.glob(os.path.join(RUNS, c["run"], "attempt*/jobs/dev", c["trial"], "")))
    b = {}
    for f in glob.glob(os.path.join(hits[0], "agent/*.txt")) if hits else []:
      m = BUDGET_RE.findall(open(f, errors="replace").read())
      if m:
        b = json.loads(m[-1])
    rows.append((task, float(c["reward"]), b.get("usd", 0.0), b.get("elapsed_sec", 0.0) / 60))
  score = sum(r[1] for r in rows) / (N_DEV if only is None else len(rows))
  cost = np.mean([r[2] for r in rows])
  return {"score": score, "cost": cost, "minutes": np.mean([r[3] for r in rows]), "spd": score / cost,
          "n": len(rows), "rows": rows}


def main() -> None:
  ext = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "harnesses/opencode/artifacts/manifest.json")
  plain = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/ple-opencode-plain/artifacts/manifest.json")
  common = set(json.load(open(plain))["tasks"]) & set(json.load(open(ext))["tasks"])
  entry = run_stats(ext)  # the entry's 29 tasks, for the footnote
  plain_all = run_stats(plain)  # for the per-task panel (marks the tasks plain did not score)
  v = {"published OpenCode\nharness (leaderboard)": {**DEFAULT, "spd": DEFAULT["score"] / DEFAULT["cost"], "n": N_DEV},
       "baseline wrapper\n(our run)": run_stats(plain, common), "our harness": run_stats(ext, common)}
  nc = len(common)
  names = list(v)
  fig = plt.figure(figsize=(15, 8.4))
  gs = fig.add_gridspec(2, 4, height_ratios=[1, 1.25], hspace=0.5, wspace=0.38)
  kpis = [("score", f"Mean score (ours: the {nc} tasks both scored)", "{:.3f}"), ("cost", "Cost per task (US$)", "${:.2f}"),
          ("minutes", "Runtime per task (min)", "{:.0f}"), ("spd", "Score per US$", "{:.3f}")]
  for i, (k, title, fmt) in enumerate(kpis):
    ax = fig.add_subplot(gs[0, i])
    vals = [v[n][k] for n in names]
    bars = ax.bar(range(3), vals, color=[COLORS[n] for n in names], width=0.62)
    for b, x in zip(bars, vals):
      ax.text(b.get_x() + b.get_width() / 2, x, fmt.format(x), ha="center", va="bottom", fontsize=10, fontweight="bold")
    ax.set_xticks(range(3), ["published\nOpenCode harness", "baseline\nwrapper", "our\nharness"], fontsize=8.5)
    ax.set_title(title, fontsize=10.5)
    ax.set_ylim(0, max(vals) * 1.22)
    ax.spines[["top", "right"]].set_visible(False)

  ax = fig.add_subplot(gs[1, :2])
  p, e = v["baseline wrapper\n(our run)"], v["our harness"]
  ps = {t: s for t, s, *_ in plain_all["rows"]}
  es = {t: s for t, s, *_ in entry["rows"]}
  order = sorted(es, key=lambda t: -(es[t] - ps.get(t, 0)))
  x = np.arange(len(order))
  d = [es[t] - ps[t] if t in ps else np.nan for t in order]
  ax.bar(x, [0 if np.isnan(q) else q for q in d], color=["#0abbf0" if q > 0 else "#991753" for q in np.nan_to_num(d)])
  for xi, q in zip(x, d):
    if np.isnan(q):
      ax.text(xi, 0.02, "baseline: not scored", rotation=90, fontsize=7, ha="center", va="bottom", color="#888")
  ax.axhline(0, color="k", lw=0.8)
  ax.set_xticks(x, [t[:28] for t in order], rotation=70, ha="right", fontsize=7)
  ax.set_ylabel("score: our harness - baseline")
  ax.set_title("Per task: our harness minus the baseline wrapper (same model, judge and budgets)", fontsize=10.5)
  ax.spines[["top", "right"]].set_visible(False)

  ax = fig.add_subplot(gs[1, 2:])
  for n, mk, sz in (("baseline wrapper\n(our run)", "o", 26), ("our harness", "o", 26)):
    ax.scatter([r[2] for r in v[n]["rows"]], [r[1] for r in v[n]["rows"]], s=sz, color=COLORS[n], alpha=0.55, lw=0)
  for n, mk, sz in zip(names, ("D", "P", "*"), (150, 170, 260)):
    ax.scatter(v[n]["cost"], v[n]["score"], s=sz, marker=mk, color=COLORS[n], edgecolor="k", zorder=5,
               label=n.replace("\n", " ") + f": {v[n]['score']:.3f} at ${v[n]['cost']:.2f}")
  ax.set_xlabel("cost per task (US$)")
  ax.set_ylabel("score")
  ax.set_ylim(-0.03, 1.05)
  ax.set_title(f"Score vs. cost (dots: tasks of our two runs, large markers: means over {nc} tasks)", fontsize=10.5)
  ax.legend(fontsize=8, frameon=False, loc="upper right")
  ax.spines[["top", "right"]].set_visible(False)
  fig.suptitle("OpenCode CLI + Gemini 4 Hydrogen on the PLE dev set: published OpenCode harness vs. our baseline wrapper vs. our harness",
               fontsize=13.5, fontweight="bold")
  both = sorted(set(ps) & set(es))
  fig.text(0.5, -0.2,
           f"Published OpenCode harness: PLE dev leaderboard, mean of 3 runs, judge Claude Opus 5.5. Our runs: 1 run per task, judge Gemini 4 "
           f"Carbon; baseline wrapper {plain_all['n']}/{N_DEV} tasks scored (the others failed in the evaluator's image build), our harness "
           f"{entry['n']}/{N_DEV}.\nOur bars and means use the {len(both)} tasks both runs scored. The entry over all {N_DEV} tasks: "
           f"score {entry['score']:.3f} at ${entry['cost']:.2f} per task ({entry['spd']:.3f} per US$). "
           f"Cost at Hydrogen list price incl. cached reads.",
           ha="center", fontsize=8.5, color="#555")
  out = os.path.join(HERE, "default_plain_ext.png")
  fig.savefig(out, dpi=150, bbox_inches="tight")
  for n in names:
    print(n.replace("\n", " "), {k: (round(x, 3) if isinstance(x, float) else x) for k, x in v[n].items() if k != "rows"})
  print("->", out)


if __name__ == "__main__":
  main()
