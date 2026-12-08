"""Our current build (opencode harness, Gemini 4 Hydrogen, runs/hydrogen_dev_scores.csv, Carbon judge) against the
PLE dev leaderboard (runs/charts/ple_dev_leaderboard.py, ple-bench.com/leaderboard?set=dev).
Usage: ours_vs_ple.py OUT.png"""
import csv, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import NullFormatter

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "ple_dev_leaderboard.py")).read()
ns = {}
exec(src[src.index("H = ["):src.index("OURS =")], ns)  # H (harness names) and D (model -> cells)
H, D = ns["H"], ns["D"]
rows = list(csv.DictReader(open(os.path.join(HERE, "..", "hydrogen_dev_scores.csv"))))
tasks = [(r["task"], float(r["score_judge_carbon"]), float(r["cost_usd"]), r["domain"]) for r in rows]
n = len(tasks)
our_s = sum(t[1] for t in tasks) / n
our_c = sum(t[2] for t in tasks) / n

GOLD, OURS, GREY = "#dca31c", "#991753", "#c4c4c4"
fig, (ax, bx) = plt.subplots(1, 2, figsize=(14, 6.4), gridspec_kw={"width_ratios": [1.55, 1]})

# left: score vs cost per task
for m, cells in D.items():
  if m == "Gemini 4 Hydrogen":
    continue
  pts = [c for c in cells if c]
  if max(p[0] for p in pts) < 0.1:
    continue
  ax.scatter([p[1] for p in pts], [p[0] for p in pts], s=14, color=GREY, zorder=1,
             label="other models × harnesses (ple-bench)" if m == "Gemini 4 Neon" else None)
for h, c in zip(H, D["Gemini 4 Hydrogen"]):
  ax.scatter(c[1], c[0], s=60, color=GOLD, edgecolor="#333333", linewidth=.6, zorder=3,
             label="Gemini 4 Hydrogen × harness (ple-bench)" if h == "claude-code" else None)
  off, ha = {"pi": ((0, 9), "center"), "opencode": ((-9, 6), "right"), "claude-code": ((9, 4), "left"),
             "agy": ((9, -11), "left")}.get(h, ((9, -3), "left"))
  ax.annotate(h, (c[1], c[0]), xytext=off, textcoords="offset points", fontsize=8, ha=ha, color="#333333")
ax.scatter([t[2] for t in tasks], [t[1] for t in tasks], s=22, color=OURS, alpha=.35, zorder=2,
           label=f"our build, single tasks ({n})")
ax.scatter(our_c, our_s, s=260, marker="*", color=OURS, edgecolor="#333333", linewidth=.6, zorder=4,
           label=f"our build, mean of {n} tasks")
ax.annotate(f"our build\n{our_s:.3f} / ${our_c:.2f}", (our_c, our_s), xytext=(-12, -30),
            textcoords="offset points", fontsize=9, ha="right", color=OURS, fontweight="bold")
ref = D["Gemini 4 Hydrogen"][H.index("opencode")]
ax.annotate("", xy=(our_c, our_s), xytext=(ref[1], ref[0]),
            arrowprops=dict(arrowstyle="->", color=OURS, lw=1, ls="--"))
ax.set_xscale("log"); ax.set_xlim(1.1, 60); ax.set_ylim(-.02, 1.02)
ax.xaxis.set_minor_formatter(NullFormatter())
ax.set_xticks([1.5, 2, 3, 5, 10, 20, 50]); ax.set_xticklabels(["$1.5", "$2", "$3", "$5", "$10", "$20", "$50"])
ax.set_xlabel("Cost per task (US$, list price, log scale)"); ax.set_ylabel("Score")
ax.set_title("Score vs. cost per task", fontsize=11, color="#333333")
ax.grid(color="#e0e0e0", which="both", lw=.6); ax.set_axisbelow(True)
ax.legend(fontsize=8, loc="upper right", frameon=False)

# right: score per dollar
bars = [(f"our build\n({n} tasks)", our_s / our_c, OURS)]
bars += [(f"Hydrogen\n{h}", c[0] / c[1], GOLD) for h, c in zip(H, D["Gemini 4 Hydrogen"])]
best = {}
for m, cells in D.items():
  if m == "Gemini 4 Hydrogen":
    continue
  for h, c in zip(H, cells):
    if c and c[0] >= .3 and (m not in best or c[0] / c[1] > best[m][1]):
      best[m] = (h, c[0] / c[1])
for m in ("Gemini 4 Carbon", "Gemini 4 Neon", "Claude Opus 5.5"):
  bars.append((f"{m}\n{best[m][0]} (best)", best[m][1], GREY))
bars.sort(key=lambda b: b[1])
bx.barh([b[0] for b in bars], [b[1] for b in bars], color=[b[2] for b in bars], edgecolor="#333333", lw=.4)
for i, b in enumerate(bars):
  bx.text(b[1] + .003, i, f"{b[1]:.3f}", va="center", fontsize=8, color="#333333")
bx.set_xlabel("Score per US$ per task"); bx.set_title("Efficiency: score ÷ cost per task", fontsize=11, color="#333333")
bx.tick_params(axis="y", labelsize=8); bx.grid(axis="x", color="#e0e0e0", lw=.6); bx.set_axisbelow(True)
bx.set_xlim(0, max(b[1] for b in bars) * 1.15)
for a in (ax, bx):
  for s in ("top", "right"):
    a.spines[s].set_visible(False)

fig.suptitle("Our build (opencode harness + Gemini 4 Hydrogen) vs. PLE dev leaderboard", fontsize=12, color="#333333")
fig.text(.01, .01, f"Our build: {n} of 29 dev tasks, 1 run each, judge Gemini 4 Carbon, harness 9d0759a. ple-bench: all 29 tasks, "
         "3 runs, judge Claude Opus 5.5 (read 2026-12-07). Not directly comparable: task subset and judge differ.",
         fontsize=7.5, color="#777777")
fig.tight_layout(rect=(0, .03, 1, .96)); fig.savefig(sys.argv[1], dpi=200)
