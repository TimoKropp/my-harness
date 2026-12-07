# Renders wind_runs_scatter.png from the data embedded in wind_runs.html:
#   uv run --no-project --with matplotlib python runs/charts/plot_runs.py runs/charts/wind_runs.html runs/charts/wind_runs_scatter.png
import re, json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
html = open(sys.argv[1]).read()
fams = json.loads(re.search(r"const FAMS=(\[.*?\])", html).group(1))
colors = json.loads(re.search(r"COLORS=(\[.*?\])", html).group(1))
data = json.loads(re.search(r"DATA=(\{.*?\});\n", html).group(1))
OFFSET = {("cost", "plan-verify"): (-6, 5), ("cost", "opencode efficiency"): (-6, 6), ("cost", "opencode-hydrogen run 2"): (-6, 5)}
fig, axes = plt.subplots(1, 2, figsize=(13, 5.2), dpi=150)
for ax, key, xl, title in ((axes[0], "cost", "Kosten (Listenpreis, USD)", "Score vs. Kosten"),
                           (axes[1], "min", "Laufzeit (min)", "Score vs. Laufzeit")):
  for f, c in zip(fams, colors):
    pts = data[f]
    ax.scatter([p[key] for p in pts], [p["score"] for p in pts], s=60, color=c, label=f, zorder=3)
    for p in pts:
      ax.annotate(p["name"].replace(f + " ", "").replace("baseline", f), (p[key], p["score"]),
                  textcoords="offset points", xytext=OFFSET.get((key, p["name"]), (5, 4)),
                  ha="right" if (key, p["name"]) in OFFSET else "left", fontsize=7, color="#333333")
  ax.set_title(title, color="#333333"); ax.set_xlabel(xl, color="#333333"); ax.set_ylabel("Score", color="#333333")
  ax.set_xlim(0, 100 if key == "min" else None); ax.set_ylim(-0.005, 0.30); ax.grid(color="#e0e0e0", zorder=0)
  for s in ax.spines.values(): s.set_color("#cccccc")
h, l = axes[0].get_legend_handles_labels()
fig.legend(h, l, loc="lower center", ncol=len(l), fontsize=9, frameon=False)
fig.suptitle("wind-diaphragm-shear, alle Läufe (Gemini 3.8 Flash; opencode-hydrogen: Gemini 4 Hydrogen; Einzelläufe)", color="#333333")
fig.tight_layout(rect=(0, 0.06, 1, 1)); fig.savefig(sys.argv[2], facecolor="white")
