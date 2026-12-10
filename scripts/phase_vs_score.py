"""Which phases of a run go with a higher score? (29 dev tasks, our opencode extension + Hydrogen)

The score is only graded once, at the end, so a single phase cannot be scored on its own. This script
compares the 29 tasks instead: per task it measures how cost and time were spent per activity (same
classification as runs/charts/cost_over_runtime.py) and how the analysis code was revised, and ranks
each measure by its Spearman correlation with the task's score.

Code revisions: a write/edit of a .py file that had already been run before.
  - "fix" if the latest run of that file failed (exit code != 0 or tool error),
  - "improve" if it succeeded (the model changed working code, e.g. a better method or a correction).

Usage: phase_vs_score.py <kit run dir>... (same dirs as cost_over_runtime.py)
Writes runs/phase_vs_score.csv (one row per task) and runs/charts/phase_vs_score.png.
"""
import csv
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "runs/charts"))
sys.path.insert(0, HERE)
import cost_over_runtime as cor
import run_config as rc  # noqa: E402
from trajectory_stats import failed  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["text.parse_math"] = False
HARNESS_ZEROS = rc.zeros({"division-26-specifications", "data-hall-mep-routing", "data-hall-mep-routing-offset"})
PY_FILE_RE = re.compile(r"([\w./-]+\.py)\b")


def revisions(job: str) -> dict:
  """Revision counts and their timing from the trajectory (calls in order)."""
  t = json.load(open(os.path.join(job, "agent/trajectory.json"), encoding="utf-8"))
  last_ok = {}  # basename -> did its latest run succeed
  fix = imp = 0
  imp_steps, n = [], 0
  for s in t["steps"]:
    if s["source"] != "agent":
      continue
    res = {r.get("source_call_id"): r.get("content", "") for r in (s.get("observation") or {}).get("results", [])}
    for tc in s.get("tool_calls") or []:
      a = tc.get("arguments") or {}
      text = a.get("command") or a.get("path") or ""
      if cor.SETUP_RE.search(json.dumps(a)):
        continue
      n += 1
      content = res.get(tc.get("tool_call_id"), "")
      content = content if isinstance(content, str) else json.dumps(content)
      fn = tc["function_name"]
      if fn in ("write_file", "edit_file") and text.endswith(".py"):
        b = os.path.basename(text)
        if b in last_ok:
          if last_ok[b]:
            imp += 1
            imp_steps.append(n)
          else:
            fix += 1
      elif fn == "exec" and cor.PY_RUN_RE.search(text):
        for p in PY_FILE_RE.findall(text):
          last_ok[os.path.basename(p)] = not failed(content)
  return {"fix": fix, "improve": imp, "n_calls": n,
          "improve_late": sum(1 for k in imp_steps if k > 0.5 * n)}


def features(s: dict, job: str) -> dict:
  t0, end = s["t0"], s["end"]
  cost = np.array(s["cost"])
  cats = np.array(s["cats"])
  starts = np.array([r[0] - t0 for r in s["reqs"]])
  f = {"cost_usd": s["total"], "minutes": end / 60}
  for c in cor.CATS[:4]:
    f["share " + c] = cost[cats == c].sum() / cost.sum()
  deliv = starts[cats == "produce deliverables"]
  f["first deliverable (% of runtime)"] = deliv.min() / end if len(deliv) else 1.0
  runs = starts[cats == "run analysis"]
  f["first analysis run (% of runtime)"] = runs.min() / end if len(runs) else 1.0
  r = revisions(job)
  f["code revisions: fix"] = r["fix"]
  f["code revisions: improve"] = r["improve"]
  f["improve revisions in 2nd half"] = r["improve_late"]
  f["tool calls"] = r["n_calls"]
  return f


def ranks(v) -> np.ndarray:
  """Ranks with ties sharing their average rank."""
  v = np.asarray(v, float)
  order = np.argsort(v, kind="mergesort")
  r = np.empty(len(v))
  r[order] = np.arange(len(v), dtype=float)
  for u in np.unique(v):
    m = v == u
    r[m] = r[m].mean()
  return r


def spearman(x, y) -> float:
  """Spearman's rho with tie handling; nan when either side is constant."""
  rx, ry = ranks(x), ranks(y)
  if rx.std() == 0 or ry.std() == 0:
    return float("nan")
  return float(np.corrcoef(rx, ry)[0, 1])


def perm_p(x, y, n=5000, seed=0) -> float:
  rng = np.random.default_rng(seed)
  r0 = abs(spearman(x, y))
  y = np.array(y)
  return float(np.mean([abs(spearman(x, rng.permutation(y))) >= r0 for _ in range(n)]))


def main() -> None:
  scores = {r["task"]: (float(r["score_judge_carbon"]), r["domain"])
            for r in csv.DictReader(open(os.path.join(ROOT, "runs/opencode_full_dev.csv")))}
  jobs = {}
  if rc.MANIFEST:  # the trials behind a harness's claimed scores, scores from the same manifest
    dom = rc.domains()
    mj = rc.manifest_jobs()
    scores = {t: (r, dom.get(t, "?")) for t, (_, r) in mj.items()}
    jobs = {os.path.basename(j.rstrip("/")).split("__")[0]: j for j, _ in mj.values()}
  for d in sorted(sys.argv[1:]):
    for job in glob.glob(os.path.join(d, "attempt1/jobs/dev/*/")):
      if os.path.exists(os.path.join(job, "agent/egress.log")):
        jobs[os.path.basename(job.rstrip("/")).split("__")[0]] = job
  rows = []
  for short, job in sorted(jobs.items()):
    task = next((t for t in scores if t.startswith(short)), None)
    if task is None:
      continue
    s = cor.task_series(job)
    rows.append({"task": task, "domain": scores[task][1], "score": scores[task][0], **features(s, job), "_s": s})
  keys = [k for k in rows[0] if k not in ("task", "domain", "score", "_s")]
  with open(os.path.join(ROOT, f"runs/phase_vs_score{rc.SUFFIX}.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=[k for k in rows[0] if k != "_s"])
    w.writeheader()
    for r in rows:
      w.writerow({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items() if k != "_s"})

  clean = [r for r in rows if r["task"] not in HARNESS_ZEROS]
  print(f"tasks {len(rows)} ({len(clean)} without harness-failure zeros)")
  print(f"{'measure':38s} {'rho all':>8s} {'p':>6s} {'rho clean':>10s} {'p':>6s}  mean (top half / bottom half)")
  res = []
  med = np.median([r["score"] for r in clean])
  for k in keys:
    if len({r[k] for r in clean}) < 2:
      print(f"{k:38s} constant over the tasks, left out")
      continue
    a = spearman([r[k] for r in rows], [r["score"] for r in rows])
    pa = perm_p([r[k] for r in rows], [r["score"] for r in rows])
    c = spearman([r[k] for r in clean], [r["score"] for r in clean])
    pc = perm_p([r[k] for r in clean], [r["score"] for r in clean])
    hi = np.mean([r[k] for r in clean if r["score"] > med])
    lo = np.mean([r[k] for r in clean if r["score"] <= med])
    res.append((k, a, pa, c, pc, hi, lo))
    print(f"{k:38s} {a:8.2f} {pa:6.3f} {c:10.2f} {pc:6.3f}  {hi:.2f} / {lo:.2f}")
  plot(rows, clean, res, med)


def plot(rows, clean, res, med) -> None:
  fig = plt.figure(figsize=(15, 9.5))
  gs = fig.add_gridspec(2, 2, height_ratios=[1, 1], width_ratios=[1.05, 1], hspace=0.42, wspace=0.28)
  # (a) correlation bars
  ax = fig.add_subplot(gs[:, 0])
  res_s = sorted(res, key=lambda x: x[3])
  y = np.arange(len(res_s))
  cols = ["#00644b" if r[3] > 0 else "#991753" for r in res_s]
  for i, r in enumerate(res_s):
    ax.barh(i, r[3], color=cols[i], alpha=1.0 if r[4] < 0.05 else (0.7 if r[4] < 0.15 else 0.3))
    ax.text(r[3] + (0.02 if r[3] >= 0 else -0.02), i, f"{r[3]:+.2f} (p={r[4]:.2f})", va="center",
            ha="left" if r[3] >= 0 else "right", fontsize=8.5)
  ax.set_yticks(y)
  ax.set_yticklabels([r[0] for r in res_s], fontsize=9)
  ax.axvline(0, color="k", lw=0.8)
  ax.set_xlim(-0.85, 0.85)
  ax.set_xlabel("Spearman correlation with task score")
  ax.set_title(f"(a) Which measures go with a higher score?\n{len(clean)} tasks (harness-failure zeros left out); "
               "dark bars p < 0.05, permutation test", fontsize=10.5)
  for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)

  # (b) activity mix over normalized runtime, top vs bottom half
  ax2 = fig.add_subplot(gs[0, 1])
  bins = np.linspace(0, 1, 11)
  width = 0.38
  for j, (grp, lab, off) in enumerate([([r for r in clean if r["score"] > med], "top half", -0.2),
                                       ([r for r in clean if r["score"] <= med], "bottom half", 0.2)]):
    mix = np.zeros((4, 10))
    for r in grp:
      s = r["_s"]
      st = np.array([q[0] - s["t0"] for q in s["reqs"]]) / s["end"]
      idx = np.clip(np.digitize(st, bins) - 1, 0, 9)
      for ci, c in enumerate(cor.CATS[:4]):
        m = np.array(s["cats"]) == c
        np.add.at(mix[ci], idx[m], np.array(s["cost"])[m] / s["total"])
    mix /= len(grp)
    bottom = np.zeros(10)
    for ci, c in enumerate(cor.CATS[:4]):
      ax2.bar(np.arange(10) + off, mix[ci], width, bottom=bottom, color=cor.CAT_COLORS[c],
              label=c if j == 0 else None, edgecolor="white", lw=0.4, hatch=None if j == 0 else "//")
      bottom += mix[ci]
  ax2.set_xticks(np.arange(10))
  ax2.set_xticklabels([f"{10*i}-{10*i+10}" for i in range(10)], fontsize=8)
  ax2.set_xlabel("share of each task's runtime (%)   left bar: top half by score, right bar (hatched): bottom half")
  ax2.set_ylabel("share of task cost")
  ax2.set_title(f"(b) Where the cost goes over the run: top half (score > {med:.2f}) vs bottom half", fontsize=10.5)
  ax2.legend(fontsize=8, ncol=2, frameon=False)
  for sp in ("top", "right"):
    ax2.spines[sp].set_visible(False)

  # (c) scatter of the strongest measure
  best = max(res, key=lambda x: abs(x[3]))
  ax3 = fig.add_subplot(gs[1, 1])
  dc = {"Civil": "#2896af", "Electrical": "#dca31c", "Mechanical": "#991753", "Structural": "#00644b"}
  for r in rows:
    z = r["task"] in HARNESS_ZEROS
    ax3.scatter(r[best[0]], r["score"], s=40, color="white" if z else dc.get(r["domain"], "#888"),
                edgecolor=dc.get(r["domain"], "#888"), lw=1.3, zorder=3)
  for d, c in dc.items():
    ax3.scatter([], [], color=c, label=d, s=30)
  ax3.scatter([], [], color="white", edgecolor="#888", label="harness-failure zero", s=30)
  ax3.legend(fontsize=8, frameon=False, ncol=1, loc="upper right")
  ax3.set_xlabel(best[0])
  ax3.set_ylabel("task score (Carbon judge)")
  ax3.set_ylim(-0.03, 1.15)
  ax3.set_title(f"(c) Strongest measure: {best[0]} (rho {best[3]:+.2f})", fontsize=10.5)
  for sp in ("top", "right"):
    ax3.spines[sp].set_visible(False)
  fig.suptitle(f"{rc.LABEL} + Gemini 4 Hydrogen, {len(rows)} PLE dev tasks: run phases vs. final score",
               fontsize=13, fontweight="bold")
  fig.text(0.5, 0.01, "Correlation over tasks, not cause: harder tasks may both score lower and need more of one activity. "
           "Score is graded once at the end; intermediate states are not graded.", ha="center", fontsize=8.5, color="#555")
  out = os.path.join(ROOT, f"runs/charts/phase_vs_score{rc.SUFFIX}.png")
  fig.savefig(out, dpi=150, bbox_inches="tight")
  print("->", out)


if __name__ == "__main__":
  main()
