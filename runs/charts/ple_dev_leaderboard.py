"""Score vs cost per task on the PLE dev set (29 tasks), from https://ple-bench.com/leaderboard?set=dev
(read 2026-12-07; mean of 3 runs per pair; cost = US$ per task at list prices incl. cached reads;
cells for sub-$1 models are approximate: the page prints cost and minutes without a separator).
Usage: plot script OUT.png"""
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

H = ["claude-code", "agy", "pi", "opencode", "hermes", "codex", "openhands"]
# model: [(score, cost) per harness in H order]; None = not run / no cost published
D = {
 "Gemini 4 Neon":     [(.563,7.94),(.591,8.84),(.563,8.78),(.539,7.18),(.599,13.01),(.593,16.83),(.515,15.40)],
 "Gemini 4 Carbon":   [(.553,17.71),(.538,5.10),(.449,13.48),(.492,11.88),(.507,15.49),(.507,12.55),(.281,22.68)],
 "Claude Opus 5.5":   [(.551,17.30),(.496,42.32),(.474,13.29),(.492,11.87),(.526,17.17),(.549,30.38),(.525,14.72)],
 "GPT 6 Astra":       [None,None,None,None,None,(.530,8.42),None],
 "Gemini 4 Hydrogen": [(.492,3.99),(.461,4.60),(.502,3.82),(.501,3.64),(.502,7.56),(.460,23.21),(.301,14.98)],
 "Gemini 4 Argon":    [(.473,7.62),(.439,6.36),(.471,5.29),(.406,6.49),(.454,7.00),(.431,7.00),(.350,7.23)],
 "Claude Sonnet 5.5": [(.438,22.61),(.460,33.89),(.423,11.51),(.418,10.40),(.410,14.82),(.419,38.34),(.449,14.43)],
 "Claude Fable 5.1":  [(.441,18.21),(.416,25.08),(.448,16.59),(.415,19.07),(.427,23.49),(.416,36.85),(.390,31.95)],
 "Claude Opus 5":     [(.422,18.53),(.446,29.59),(.377,14.65),(.387,13.96),(.381,15.05),(.388,25.36),(.405,19.14)],
 "Claude Fable 5":    [(.356,27.66),(.365,54.19),(.307,18.59),(.353,22.87),(.318,26.15),(.350,30.19),(.337,26.64)],
 "Grok 4.7":          [(.274,12.49),(.304,16.81),(.353,5.35),(.307,10.30),(.311,10.95),(.267,6.85),(.272,10.72)],
 "Gemini 3.8 Flash":  [(.303,2.43),(.243,2.68),(.270,2.24),(.261,2.06),(.186,2.26),(.272,3.56),(.265,3.20)],
 "GLM 5.2":           [(.231,19.17),(.214,12.71),(.213,16.25),None,(.238,11.71),(.260,14.14),(.221,18.77)],
 "DeepSeek-V4.1-Flash":[(.128,3.71),(.080,3.50),(.203,4.07),(.221,3.00),(.047,2.71),(.059,2.10),(.050,2.00)],
 "Gemini 3.1 Pro":    [(.135,4.61),(.135,2.70),(.126,3.19),(.118,2.91),(.131,2.92),(.133,4.40),(.126,6.93)],
 "Qwen3 Coder 480B":  [(.046,.11),(.048,.49),(.045,.12),(.034,.11),(.061,.16),(.039,.11),(.051,.18)],
 "Kimi K2 Thinking":  [(.041,.26),(.040,.29),(.046,.22),(.054,.30),(.057,.31),(.027,.28),(.052,.25)],
 "Gemma 4 26B":       [(.035,.50),(.052,.21),(.033,.28),(.040,.42),(.029,.26),(.007,.14),(.053,.84)],
 "MiniMax M2":        [(.046,.12),(.042,.33),(.048,.096),(.034,.075),(.044,.10),(.040,.084),(.030,.12)],
 "gpt-oss 120B":      [(.042,.096),None,(.043,.13),(.039,.15),(.045,.17),(.038,.21),(.036,.15)],
 "Qwen3-Next 80B":    [(.022,.51),(.009,.40),(.014,.99),(.016,.27),(.017,.45),(.025,.43),(.026,.50)],
 "Llama 4 Maverick":  [(.004,.084),(.001,.060),(.007,.090),(.000,.004),(.002,.061),(.000,.086),(.007,.19)],
}
OURS = [  # (label, score, cost/task, n_tasks) - our own opencode-hydrogen runs, NOT the full dev set
]
HY = "#dca31c"; GREY = "#b8b8b8"; MARK = dict(zip(H, "osD^vPX"))

fig, ax = plt.subplots(figsize=(11, 6.5))
for m, cells in D.items():
  if m == "Gemini 4 Hydrogen":
    continue
  xs = [c[1] for c in cells if c]; ys = [c[0] for c in cells if c]
  if max(ys) < 0.1:
    continue  # models below 0.1 on every harness (all under $1 per task) are left out
  ax.scatter(xs, ys, s=16, color=GREY, zorder=1)
  best = max((c for c in cells if c), key=lambda c: c[0])
  ax.annotate(m, (best[1], best[0]), xytext={"Gemini 4 Carbon": (4, 6), "Claude Opus 5.5": (4, -10), "Claude Opus 5": (4, -10)}.get(m, (4, 3)), textcoords="offset points", fontsize=7, color="#888888")
for h, c in zip(H, D["Gemini 4 Hydrogen"]):
  ax.scatter(c[1], c[0], s=70, marker=MARK[h], color=HY, edgecolor="#333333", linewidth=.6, zorder=3, label=f"Hydrogen · {h}")
  off = {"pi": (-8, 8), "opencode": (-8, -14), "claude-code": (8, -14)}.get(h, (6, -3))
  ax.annotate(f"{h} {c[0]:.3f} / ${c[1]:.2f}", (c[1], c[0]), xytext=off, textcoords="offset points",
              fontsize=8, color="#333333", ha="right" if h in ("pi", "opencode") else "left")
for lab, s, c, n in OURS:
  ax.scatter(c, s, s=90, marker="*", color="#991753", zorder=4, label=lab)
ax.set_xscale("log"); ax.set_xlim(1.8, 65); ax.set_ylim(.0, .65)
from matplotlib.ticker import NullFormatter; ax.xaxis.set_minor_formatter(NullFormatter())
ax.set_xticks([2, 3, 5, 10, 20, 30, 50]); ax.set_xticklabels(["$2", "$3", "$5", "$10", "$20", "$30", "$50"])
ax.set_xlabel("Cost per task (US$, list price, log scale)"); ax.set_ylabel("Dev-set score (29 tasks, mean of 3 runs)")
ax.grid(color="#e0e0e0", which="both", linewidth=.6); ax.set_axisbelow(True)
for s in ("top", "right"):
  ax.spines[s].set_visible(False)
ax.set_title("PLE dev set: score vs. cost per task, all model × harness pairs (grey) and Gemini 4 Hydrogen (gold)\n"
             "source: ple-bench.com/leaderboard?set=dev, read 2026-12-07", fontsize=10, color="#333333")
ax.legend(fontsize=7.5, loc="lower right", frameon=False)
ax.text(1.85, .01, "not shown: 9 models scoring < 0.1 on every harness (all under $1/task)", fontsize=7, color="#888888")
fig.tight_layout(); fig.savefig(sys.argv[1], dpi=200)
