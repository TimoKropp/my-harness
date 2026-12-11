"""Figure: where the score is lost, per harness, on the dev set.

A  Hydrogen, 27 paired tasks: outcome of each run (score >= 0.5, partial, answered but 0, no final answer,
   no model response because of rate limits).
B  Hydrogen, same runs: score points (out of 27) earned, and lost by cause. "Answered, scored 0": the
   deliverable failed the grader's hard gate or was not gradable. "Partial": deductions on runs that
   scored (missed check families, cost objective, judge). The graders are task-specific, so the cause
   of partial deductions is not split further.
C  Gemma 4 26B, 24 tasks: how each run ended.

Data: runs/compare_plain.csv (Hydrogen), runs/gemma/gemma_runs.csv (Gemma). Writes failure_breakdown.png.
"""
import csv
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.dirname(HERE)
H = [("submission", "our harness"), ("plain opencode", "baseline wrapper")]

hyd = list(csv.DictReader(open(os.path.join(RUNS, "compare_plain.csv"))))
gem = list(csv.DictReader(open(os.path.join(RUNS, "gemma/gemma_runs.csv"))))
PLAN_RE = re.compile(r"^(I have begun|I will|The task requires|I've spent|I've analyzed|I have analyzed|"
                     r"I have successfully extracted)")


def outcome(r):
  s = float(r["score"])
  if r["no_model_response"] == "True":
    return "rate-limited (no model response)"
  if r["final_answer"] != "True":
    return "no final answer"
  if s == 0:
    return "answered, scored 0"
  return "score ≥ 0.5" if s >= 0.5 else "answered, 0 < score < 0.5"


A_CATS = [("score ≥ 0.5", "#00644b"), ("answered, 0 < score < 0.5", "#57b9cf"), ("answered, scored 0", "#dca31c"),
          ("no final answer", "#991753"), ("rate-limited (no model response)", "#c4c4c4")]
B_CATS = [("earned", "#00644b"), ("lost: partial deductions", "#57b9cf"), ("lost: answered, scored 0", "#dca31c"),
          ("lost: no final answer", "#991753"), ("lost: rate-limited runs", "#c4c4c4")]
C_CATS = [("completion message", "#57b9cf"), ("plan or progress note", "#dca31c"),
          ("context summary taken as answer", "#d25f82"), ("endpoint rejected request / silent exit", "#991753")]


def gemma_end(r):
  body = r["final"].split('"result": "', 1)[-1]
  if r["end"].startswith("endpoint") or r["end"].startswith("silent"):
    return "endpoint rejected request / silent exit"
  if r["end"].startswith("context summary"):
    return "context summary taken as answer"
  return "plan or progress note" if PLAN_RE.match(body) else "completion message"


fig, axes = plt.subplots(1, 3, figsize=(16, 5.6), gridspec_kw={"wspace": 0.55})
labels = [lab for _, lab in H]


def stack(ax, data, cats, fmt):
  for i, row in enumerate(data):
    left = 0.0
    for (c, col), v in zip(cats, row):
      if v:
        ax.barh(i, v, left=left, color=col, edgecolor="white", height=0.6)
        if v >= (0.9 if fmt == "{:.0f}" else 1.5):
          ax.text(left + v / 2, i, fmt.format(v), ha="center", va="center", fontsize=9,
                  color="white" if col not in ("#c4c4c4", "#fad03c") else "#333", fontweight="bold")
      left += v
  ax.set_yticks(range(len(data)), [l.replace(" ", "\n", 1) for l in data_labels])
  ax.invert_yaxis()
  ax.spines[["top", "right"]].set_visible(False)
  ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=col) for _, col in cats], labels=[c for c, _ in cats],
            loc="upper center", bbox_to_anchor=(0.45, -0.16), fontsize=8.5, frameon=False, ncol=1)


# A
data_labels = labels
A = [[sum(outcome(r) == c for r in hyd if r["harness"] == h) for c, _ in A_CATS] for h, _ in H]
stack(axes[0], A, A_CATS, "{:.0f}")
axes[0].set_xlabel("runs (27 paired tasks)")
axes[0].set_title("A  Hydrogen: outcome of each run", loc="left", fontsize=11)

# B
B = []
for h, _ in H:
  g = [r for r in hyd if r["harness"] == h]
  earned = sum(float(r["score"]) for r in g)
  lost = {c: 0.0 for c, _ in B_CATS}
  for r in g:
    o, s = outcome(r), float(r["score"])
    key = {"rate-limited (no model response)": "lost: rate-limited runs", "no final answer": "lost: no final answer",
           "answered, scored 0": "lost: answered, scored 0"}.get(o, "lost: partial deductions")
    lost[key] += 1 - s
  B.append([earned] + [lost[c] for c, _ in B_CATS[1:]])
stack(axes[1], B, B_CATS, "{:.1f}")
axes[1].set_xlabel("score points (max 27, one per task)")
axes[1].set_title("B  Hydrogen: score earned and lost by cause", loc="left", fontsize=11)

# C
data_labels = labels
C = [[sum(gemma_end(r) == c for r in gem if r["harness"] == lab) for c, _ in C_CATS] for _, lab in H]
stack(axes[2], C, C_CATS, "{:.0f}")
axes[2].set_xlabel("runs (24 tasks)")
axes[2].set_title("C  Gemma 4 26B: how each run ended", loc="left", fontsize=11)

fig.suptitle("Where the score is lost: our harness vs. baseline wrapper on the PLE dev set (1 run per task)",
             fontsize=12.5, fontweight="bold", y=1.02)
out = os.path.join(HERE, "failure_breakdown.png")
fig.savefig(out, dpi=160, bbox_inches="tight")
for (h, lab), a, b, c in zip(H, A, B, C):
  print(lab, "A", a, "B", [round(x, 2) for x in b], "C", c)
print("->", out)
