"""Score per dollar: our extension vs plain opencode vs the published dev leaderboard.

A: leaderboard landscape (mean score vs mean cost per task, all model x harness pairs) with lines of
   equal score per dollar, our two runs and the published opencode + Gemini 4 Hydrogen pair.
B: score per dollar (ratio of means) of our two runs on the same tasks, with paired bootstrap 95 % CIs
   (20,000 resamples over tasks), for all paired tasks, without the two no-model-response tasks, and on
   tasks where both gave a final answer.
C: where the money went: cost on runs that gave a final answer vs runs that ended without one.

Data: runs/compare_plain.csv (scripts/compare_plain.py), the leaderboard table in ple_dev_leaderboard.py,
and the artifacts manifests (29-task mean of the submission). Writes runs/charts/score_per_dollar.png
and runs/score_per_dollar.csv.

Usage: uv run --with numpy --with pandas --with matplotlib python runs/charts/score_per_dollar.py
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
S, P = "submission", "plain opencode"
OURS, PLAIN, GOLD, GREY = "#991753", "#2896af", "#dca31c", "#c4c4c4"

src = open(os.path.join(HERE, "ple_dev_leaderboard.py")).read()
ns: dict = {}
exec(src[src.index("H = ["):src.index("OURS =")], ns)  # H (harness names) and D (model -> cells)
LB = [(m, h, x[0], x[1]) for m, v in ns["D"].items() for h, x in zip(ns["H"], v) if x]

d = pd.read_csv(os.path.join(ROOT, "runs/compare_plain.csv"))
p = d.pivot(index="task", columns="harness", values=["score", "cost_usd", "no_model_response", "final_answer"])
tasks = list(p.index)
clean = [t for t in tasks if not (p["no_model_response"][S][t] or p["no_model_response"][P][t])]
both = [t for t in clean if p["final_answer"][S][t] and p["final_answer"][P][t]]
sub_manifest = json.load(open(os.path.join(ROOT, "harnesses/opencode/artifacts/manifest.json")))["tasks"]
sub29 = np.mean([v["reward"] or 0 for v in sub_manifest.values()])
sub29_cost = 61.8 / 29  # ledger total of the 29 entry runs (scripts/compare_plain.py / phase_vs_score)

rng = np.random.default_rng(20261210)
rows = []
for label, ts in [(f"all paired tasks\n(n={len(tasks)})", tasks),
                  (f"without no-model-\nresponse tasks (n={len(clean)})", clean),
                  (f"both gave a final\nanswer (n={len(both)})", both)]:
  s1, s0 = p["score"][S][ts].to_numpy(float), p["score"][P][ts].to_numpy(float)
  c1, c0 = p["cost_usd"][S][ts].to_numpy(float), p["cost_usd"][P][ts].to_numpy(float)
  n = len(ts)
  idx = rng.integers(0, n, (20000, n))
  b1 = s1[idx].mean(1) / c1[idx].mean(1)
  b0 = s0[idx].mean(1) / c0[idx].mean(1)
  diff = b1 - b0
  rows.append({"subset": label.replace("\n", " "), "n": n,
               "submission_score": s1.mean(), "plain_score": s0.mean(),
               "submission_usd": c1.mean(), "plain_usd": c0.mean(),
               "submission_score_per_usd": s1.mean() / c1.mean(), "plain_score_per_usd": s0.mean() / c0.mean(),
               "submission_lo": np.percentile(b1, 2.5), "submission_hi": np.percentile(b1, 97.5),
               "plain_lo": np.percentile(b0, 2.5), "plain_hi": np.percentile(b0, 97.5),
               "diff": s1.mean() / c1.mean() - s0.mean() / c0.mean(),
               "diff_lo": np.percentile(diff, 2.5), "diff_hi": np.percentile(diff, 97.5),
               "label": label})
R = pd.DataFrame(rows)
R.drop(columns="label").to_csv(os.path.join(ROOT, "runs/score_per_dollar.csv"), index=False)

fig = plt.figure(figsize=(17, 6.6))
gs = fig.add_gridspec(1, 3, width_ratios=[1.35, 1.1, 0.75], wspace=0.28)

# A: landscape
ax = fig.add_subplot(gs[0])
xs = np.linspace(0.05, 60, 400)
for k in (0.05, 0.1, 0.2):
  ax.plot(xs, k * xs, color="#e0e0e0", lw=1, zorder=0)
  ax.text(0.2 / k, 0.2, f"{k:.2f}/\\$", color="#888", fontsize=7.5, va="bottom", ha="center",
          bbox=dict(fc="white", ec="none", pad=0.5))
for m, h, s, c in LB:
  ax.scatter(c, s, s=22, color=GREY, alpha=.7, lw=0, zorder=1)
lb = next((s, c) for m, h, s, c in LB if m == "Gemini 4 Hydrogen" and h == "opencode")
ax.scatter(lb[1], lb[0], s=110, color=GOLD, edgecolor="k", lw=.6, zorder=3,
           label=f"opencode + Hydrogen, published ({lb[0]:.3f} at \\${lb[1]:.2f}: {lb[0]/lb[1]:.3f}/\\$)")
r0 = R.iloc[0]
ax.scatter(r0.plain_usd, r0.plain_score, s=110, marker="s", color=PLAIN, edgecolor="k", lw=.6, zorder=3,
           label=f"plain opencode, our run ({r0.plain_score:.3f} at \\${r0.plain_usd:.2f}: {r0.plain_score_per_usd:.3f}/\\$)")
ax.scatter(sub29_cost, sub29, s=150, marker="D", color=OURS, edgecolor="k", lw=.6, zorder=4,
           label=f"our extension, entry ({sub29:.3f} at \\${sub29_cost:.2f}: {sub29/sub29_cost:.3f}/\\$)")
ax.set_xscale("log")
ax.set_xlim(0.05, 60)
ax.set_ylim(0, 0.7)
ax.set_xlabel("mean cost per task (USD, log scale)")
ax.set_ylabel("mean dev score")
ax.set_title("A  Score vs. cost: all published model × harness pairs (grey)", fontsize=10.5, loc="left")
ax.legend(loc="upper left", fontsize=8, frameon=True, framealpha=1, edgecolor="none")
ax.grid(axis="y", color="#eee")

# B: score per dollar with CIs
ax = fig.add_subplot(gs[1])
x = np.arange(len(R))
w = 0.36
for off, col, key, lab in [(-w / 2, OURS, "submission", "our extension"), (w / 2, PLAIN, "plain", "plain opencode")]:
  v = R[f"{key}_score_per_usd"]
  ax.bar(x + off, v, w, color=col, label=lab)
  ax.errorbar(x + off, v, yerr=[v - R[f"{key}_lo"], R[f"{key}_hi"] - v], fmt="none", ecolor="k", capsize=3, lw=1)
  for xi, vi in zip(x + off, v):
    ax.text(xi, 0.006, f"{vi:.3f}", ha="center", va="bottom", color="white", fontsize=8.5, fontweight="bold")
for xi, r in zip(x, R.itertuples()):
  ax.text(xi, max(r.submission_hi, r.plain_hi) + 0.012,
          f"diff {r.diff:+.3f}\n95% CI\n[{r.diff_lo:+.3f}, {r.diff_hi:+.3f}]", ha="center", fontsize=7.5)
ax.axhline(lb[0] / lb[1], color=GOLD, ls="--", lw=1.2, label=f"opencode + Hydrogen, published ({lb[0]/lb[1]:.3f})")
ax.set_xticks(x, R["label"], fontsize=8.5)
ax.set_ylim(0, 0.37)
ax.set_ylabel("score per USD (mean score / mean cost)")
ax.set_title("B  Same model, judge and limits: score per dollar", fontsize=10.5, loc="left")
ax.legend(loc="upper left", fontsize=8.5, frameon=False)

# C: money on runs without an answer
ax = fig.add_subplot(gs[2])
for i, (h, col, lab) in enumerate([(S, OURS, "our\nextension"), (P, PLAIN, "plain\nopencode")]):
  g = d[d.harness == h]
  wasted = g[(~g.final_answer) & (~g.no_model_response)].cost_usd.sum()
  ok = g.cost_usd.sum() - wasted
  ax.bar(i, ok, 0.7, color=col)
  ax.bar(i, wasted, 0.7, bottom=ok, color="white", edgecolor=col, hatch="///")
  ax.text(i, ok / 2, f"\\${ok:.0f}\nanswered", ha="center", va="center", color="white", fontsize=8.5, fontweight="bold")
  ax.text(i, ok + wasted + 0.8, f"\\${wasted:.2f} on runs\nwithout an answer\n(score 0)", ha="center", fontsize=8.5)
ax.set_xticks([0, 1], ["our\nextension", "plain\nopencode"])
ax.set_xlim(-.6, 1.6)
ax.set_ylim(0, 72)
ax.set_ylabel(f"total cost, {len(tasks)} paired tasks (USD)")
ax.set_title("C  Where the money went", fontsize=10.5, loc="left")

fig.suptitle("Score per dollar, opencode + Gemini 4 Hydrogen on the PLE dev set "
             "(ours: 1 run, Gemini 4 Carbon judge, \\$3.50/\\$4.00 limits; published: 3 runs, Claude Opus 5.5 judge)",
             fontsize=11.5, fontweight="bold", y=0.995)
fig.savefig(os.path.join(HERE, "score_per_dollar.png"), dpi=160, bbox_inches="tight")
print(R.drop(columns="label").round(3).to_string())
