"""Submission harness vs plain opencode on the same dev tasks, with the same metrics.

Both runs are found through their artifacts manifests (harness name -> manifest), so each side uses
exactly the trials behind its claimed scores. Per task and harness: score, cost, runtime, tool calls,
failed tool calls, whether a final answer came, cost share per activity, first deliverable and first
analysis run (% of runtime), code revisions (fix / improve), and the solution trace of the final
deliverable (numbers from inputs / computed and printed / never printed, results changed on the way).

Tasks where a harness never got a model response (0 tool calls and $0, provider rate limits) are
flagged; the summary gives the paired comparison with and without them.

Writes runs/compare_plain.csv (one row per task and harness), runs/compare_plain.txt (summary) and
runs/charts/compare_plain.png.

Usage: python scripts/compare_plain.py [submission_manifest] [plain_manifest]
"""

import csv
import glob
import json
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "runs/charts"))
sys.path.insert(0, HERE)
import cost_over_runtime as cor  # noqa: E402
import phase_vs_score as pvs  # noqa: E402
import solution_trace as st  # noqa: E402
from trajectory_stats import failed  # noqa: E402

RUNS = os.path.expanduser("~/ple/runs")
DEFAULT = {
    "submission": os.path.join(ROOT, "harnesses/opencode/artifacts/manifest.json"),
    "plain opencode": os.path.expanduser("~/ple-opencode-plain/artifacts/manifest.json"),
}
COLORS = {"submission": "#0abbf0", "plain opencode": "#991753"}
# names shown in the chart (the CSV keeps the keys above)
SHOW = {"submission": "our harness", "plain opencode": "baseline wrapper"}
BUDGET_RE = re.compile(r"budget: (\{.*\})")


def job_dir(run: str, trial: str) -> str | None:
  hits = sorted(glob.glob(os.path.join(RUNS, run, "attempt*/jobs/dev", trial, "")))
  return hits[0] if hits else None


def budget(job: str) -> dict:
  for f in glob.glob(os.path.join(job, "agent/*.txt")):
    m = BUDGET_RE.findall(open(f, errors="replace").read())
    if m:
      return json.loads(m[-1])
  return {}


def final_answer(job: str) -> bool:
  for f in glob.glob(os.path.join(job, "agent/*.txt")):
    lines = [l for l in open(f, errors="replace") if l.startswith('{"type": "result"')]
    if lines:
      return "without a final answer" not in lines[-1]
  return False


INLINE_PY_RE = re.compile(r"python3?\s*(-c\b|-?\s*<<)")


def call_stats(job: str) -> dict:
  """Failed calls split into commands (exit code != 0) and file reads/writes (error:), and how the
  analysis code was run: inline in the shell (python -c / heredoc) or written to a .py file first."""
  t = json.load(open(os.path.join(job, "agent/trajectory.json"), encoding="utf-8"))
  f = {"failed_exec_calls": 0, "failed_file_calls": 0, "inline_python_runs": 0, "py_files_written": 0}
  for s in t["steps"]:
    obs = s.get("observation") or {}
    res = {r.get("source_call_id"): r.get("content", "") for r in (obs.get("results", []) if isinstance(obs, dict) else [])}
    for tc in s.get("tool_calls") or []:
      a = tc.get("arguments") or {}
      c = res.get(tc.get("tool_call_id"), "")
      c = c if isinstance(c, str) else json.dumps(c)
      fn = tc["function_name"]
      if failed(c):
        f["failed_exec_calls" if fn == "exec" else "failed_file_calls"] += 1
      if fn == "exec" and INLINE_PY_RE.search(a.get("command", "")):
        f["inline_python_runs"] += 1
      if fn in ("write_file", "edit_file") and str(a.get("path", "")).endswith(".py"):
        f["py_files_written"] += 1
  return f


def row(harness: str, task: str, reward: float, job: str) -> tuple[dict, dict | None]:
  b = budget(job)
  r = {"harness": harness, "task": task, "score": reward, "cost_usd": round(b.get("usd", 0.0), 3),
       "minutes": round(b.get("elapsed_sec", 0.0) / 60, 1), "tool_calls": b.get("tool_calls", 0),
       "final_answer": final_answer(job), "continue_rounds": b.get("continue_rounds")}
  r["no_model_response"] = r["tool_calls"] == 0 and r["cost_usd"] == 0
  if r["no_model_response"]:
    return r, None
  r.update(call_stats(job))
  s = cor.task_series(job)
  for k, v in pvs.features(s, job).items():
    if k not in ("cost_usd", "minutes", "tool calls"):
      r[k] = round(v, 3) if isinstance(v, float) else v
  finals = st.deliverable_numbers(job)
  tr = st.trace(job, finals)
  seen = tr["first"]
  r["final_numbers"] = len(finals)
  if finals:
    r["pct_from_inputs"] = round(100 * sum(a == "read inputs" for _, a in seen.values()) / len(finals), 1)
    r["pct_computed_printed"] = round(100 * sum(a != "read inputs" for _, a in seen.values()) / len(finals), 1)
    r["pct_never_printed"] = round(100 * len(finals - set(seen)) / len(finals), 1)
  r["results_changed_on_the_way"] = len(tr["changed_final"])
  return r, s


def sign_flip_p(d: np.ndarray, n=20000, seed=0) -> float:
  rng = np.random.default_rng(seed)
  obs = abs(d.mean())
  flips = rng.choice([-1, 1], size=(n, len(d)))
  return float(np.mean(np.abs((flips * d).mean(axis=1)) >= obs - 1e-12))


def curve(series: list[dict], minutes: int = 66) -> np.ndarray:
  """Mean cost per minute over the tasks (0 after a task ended)."""
  m = np.zeros((len(series), minutes))
  for i, s in enumerate(series):
    for (start, _, _, _), c in zip(s["reqs"], s["cost"]):
      k = int((start - s["t0"]) // 60)
      if 0 <= k < minutes:
        m[i, k] += c
  return m.mean(axis=0)


def main() -> None:
  paths = dict(zip(DEFAULT, sys.argv[1:3])) if len(sys.argv) > 2 else DEFAULT
  claims = {h: json.load(open(p))["tasks"] for h, p in paths.items()}
  tasks = sorted(set.intersection(*(set(c) for c in claims.values())))
  rows, series = [], {h: [] for h in paths}
  for task in tasks:
    for h in paths:
      c = claims[h][task]
      job = job_dir(c["run"], c["trial"])
      if job is None:
        print(f"missing run dir: {h} {task}")
        continue
      r, s = row(h, task, c["reward"], job)
      rows.append(r)
      if s is not None:
        series[h].append((task, s))
  keys = list(dict.fromkeys(k for r in rows for k in r))
  with open(os.path.join(ROOT, "runs/compare_plain.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=keys)
    w.writeheader()
    w.writerows(rows)

  by = {(r["harness"], r["task"]): r for r in rows}
  sub, pln = list(paths)
  out = [f"{len(tasks)} tasks measured by both harnesses ({sub} vs {pln})", ""]
  no_resp = sorted(t for t in tasks if by[(sub, t)]["no_model_response"] or by[(pln, t)]["no_model_response"])
  answered = [t for t in tasks if by[(sub, t)]["final_answer"] and by[(pln, t)]["final_answer"]]
  for label, ts in (("all tasks", tasks), ("without no-model-response tasks", [t for t in tasks if t not in no_resp]),
                    ("tasks where both gave a final answer", answered)):
    d = np.array([by[(sub, t)]["score"] - by[(pln, t)]["score"] for t in ts])
    out.append(f"{label} (n={len(ts)}): score {np.mean([by[(sub, t)]['score'] for t in ts]):.3f} vs "
               f"{np.mean([by[(pln, t)]['score'] for t in ts]):.3f}, diff {d.mean():+.3f}, sign-flip p={sign_flip_p(d):.2f}, "
               f"{sub} ahead {int((d > 0.005).sum())} / behind {int((d < -0.005).sum())} / tied {int((abs(d) <= 0.005).sum())}")
  out.append(f"no model response (provider rate limits): {', '.join(no_resp) or 'none'}")
  for h in (sub, pln):
    miss = [t for t in tasks if not by[(h, t)]["final_answer"] and t not in no_resp]
    out.append(f"{h}: no final answer despite model responses: {', '.join(miss) or 'none'}")
  out.append("")
  ok = [t for t in tasks if t not in no_resp]
  metrics = ["cost_usd", "minutes", "tool_calls", "failed_exec_calls", "failed_file_calls",
             "inline_python_runs", "py_files_written", "final_answer", "share read inputs",
             "share write analysis code", "share run analysis", "share produce deliverables",
             "first deliverable (% of runtime)", "first analysis run (% of runtime)", "code revisions: fix",
             "code revisions: improve", "final_numbers", "pct_from_inputs", "pct_computed_printed",
             "pct_never_printed", "results_changed_on_the_way"]
  out.append(f"means over the {len(ok)} tasks with model responses on both sides:")
  out.append(f"{'metric':36s} {sub:>12s} {pln:>15s}")
  for m in metrics:
    a = [float(by[(sub, t)][m]) for t in ok if by[(sub, t)].get(m) is not None]
    b = [float(by[(pln, t)][m]) for t in ok if by[(pln, t)].get(m) is not None]
    out.append(f"{m:36s} {np.mean(a):12.3f} {np.mean(b):15.3f}")
  out.append("note: 'write analysis code' and 'code revisions' count .py files written with write_file/edit_file;"
             " code run inline in the shell (python -c / heredoc) counts as 'run analysis' and its iterations are"
             " not counted as revisions (see inline_python_runs vs py_files_written)")
  out.append("")
  out.append(f"{'task':36s} {'score':>11s} {'cost $':>11s} {'minutes':>11s} {'calls':>9s}  final answer")
  for t in tasks:
    a, b = by[(sub, t)], by[(pln, t)]
    out.append(f"{t[:36]:36s} {a['score']:5.2f} {b['score']:5.2f} {a['cost_usd']:5.2f} {b['cost_usd']:5.2f} "
               f"{a['minutes']:5.1f} {b['minutes']:5.1f} {a['tool_calls']:4d} {b['tool_calls']:4d}  "
               f"{'y' if a['final_answer'] else 'n'} {'y' if b['final_answer'] else 'n'}"
               + ("  (no model response)" if t in no_resp else ""))
  text = "\n".join(out)
  open(os.path.join(ROOT, "runs/compare_plain.txt"), "w").write(text + "\n")
  print(text)
  plot(tasks, by, {h: [x for t, x in v if t in ok] for h, v in series.items()}, sub, pln, ok)


def plot(tasks, by, series, sub, pln, ok) -> None:
  fig, ax = plt.subplots(2, 2, figsize=(14, 10))
  # (a) paired scores
  a = ax[0, 0]
  order = sorted(tasks, key=lambda t: by[(sub, t)]["score"] - by[(pln, t)]["score"])
  y = np.arange(len(order))
  for i, t in enumerate(order):
    s, p = by[(sub, t)]["score"], by[(pln, t)]["score"]
    a.plot([p, s], [i, i], color="#c8c8c8", zorder=1)
  a.scatter([by[(pln, t)]["score"] for t in order], y, color=COLORS[pln], label=SHOW[pln], zorder=2)
  a.scatter([by[(sub, t)]["score"] for t in order], y, color=COLORS[sub], label=SHOW[sub], zorder=3)
  a.set_yticks(y, [t[:30] + (" *" if t not in ok else "") for t in order], fontsize=7)
  a.set_xlabel("score")
  a.set_title("score per task (* = no model response on one side)")
  a.set_ylim(-0.7, len(order) + 1.3)
  a.legend(loc="upper center", ncol=2, fontsize=8)
  a.grid(axis="x", color="#e0e0e0")
  # (b) cost over runtime
  b = ax[0, 1]
  for h in (sub, pln):
    c = curve(series[h])
    b.plot(np.arange(len(c)) + 0.5, c, color=COLORS[h], label=SHOW[h])
  b.set_xlabel("minutes since start")
  b.set_ylabel("cost per minute (US$, mean over tasks)")
  b.set_title(f"cost over runtime ({len(ok)} tasks with model responses on both sides)")
  b.legend(fontsize=8)
  b.grid(color="#e0e0e0")
  # (c) activity cost shares
  c = ax[1, 0]
  cats = cor.CATS[:4]
  w = 0.38
  for k, h in enumerate((sub, pln)):
    v = [np.mean([by[(h, t)]["share " + cat] for t in ok]) for cat in cats]
    c.bar(np.arange(len(cats)) + (k - 0.5) * w, v, w, color=COLORS[h], label=SHOW[h])
  c.set_xticks(np.arange(len(cats)), cats, fontsize=8)
  c.set_ylabel(f"share of cost (mean over {len(ok)} tasks)")
  c.set_title("where the cost goes")
  c.legend(fontsize=8)
  c.grid(axis="y", color="#e0e0e0")
  # (d) cost vs score
  d = ax[1, 1]
  for h in (sub, pln):
    d.scatter([by[(h, t)]["cost_usd"] for t in ok], [by[(h, t)]["score"] for t in ok], color=COLORS[h], label=SHOW[h], alpha=0.8)
  d.set_xlabel("cost per task (US$)")
  d.set_ylabel("score")
  d.set_title("cost vs score per task")
  d.legend(fontsize=8)
  d.grid(color="#e0e0e0")
  fig.tight_layout()
  out = os.path.join(ROOT, "runs/charts/compare_plain.png")
  fig.savefig(out, dpi=150)
  print("wrote", out)


if __name__ == "__main__":
  main()
