"""Cost over runtime for our opencode extension (Gemini 4 Hydrogen) on the PLE dev set.

Usage: cost_over_runtime.py PLE_RUN_DIR [PLE_RUN_DIR ...]

For every task trial in the run directories (the latest run wins per task):

- Model requests and their times come from agent/egress.log (one "allowed" /
  "closed" pair per request, with bytes sent and received).
- Token counts come from agent/trajectory.json (final_metrics). They are spread
  over the requests: prompt tokens by request size, uncached prompt tokens by
  the growth of the request over the previous one, output tokens by bytes
  received. Each request's cost (Hydrogen list price) is spread evenly over its
  duration. The per-request split is an estimate; each task's total is exact.
- What the model did in a request is the kind of tool call it returned (the
  trajectory's model steps, in request order).

Writes runs/charts/cost_over_runtime.png and runs/cost_over_runtime.csv.
"""
from __future__ import annotations

import collections
import csv
import datetime
import glob
import json
import os
import re
import sys
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import run_config as rc  # noqa: E402

plt.rcParams["text.parse_math"] = False  # labels contain "$"

HERE = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.dirname(HERE)
PRICE = (1.5e-6, 7.5e-8, 7.5e-6)  # Hydrogen: input, cached input, output per token
DT = 10.0  # seconds per time bin

SETUP_RE = re.compile(
    r"/opt/harness/|harness_paths\.pth|site\.getsitepackages|import deliver'$"
    r"|importlib\.import_module\(m\)|pip install --no-index")
DELIV_RE = re.compile(r"/output/|submission|make_\w+\.py|\bdeliver\.|import deliver|from deliver|zipfile|\bzip\b")
READ_RE = re.compile(r"^\s*(cat|head|tail|sed -n|grep|rg|ls|find|wc|tree|diff|pdftotext|file)\b|doc_extract|extract_docs")
PY_RUN_RE = re.compile(r"python3?\s+(-c\b|-\s*<<|[\w./-]+\.py)")
CATS = ["read inputs", "write analysis code", "run analysis", "produce deliverables", "final answer"]
CAT_COLORS = {"read inputs": "#2896af", "write analysis code": "#dca31c", "run analysis": "#991753",
              "produce deliverables": "#00644b", "final answer": "#8a94a6"}


def classify(calls: list[dict]) -> str:
  """Category of one model step from its tool calls (most specific wins)."""
  if not calls:
    return "final answer"
  kinds = []
  for tc in calls:
    fn, a = tc["function_name"], tc.get("arguments") or {}
    text = a.get("command") or a.get("path") or a.get("url") or ""
    if DELIV_RE.search(text) and (fn != "read_file" or "/output/" in text):
      kinds.append("produce deliverables")
    elif fn in ("write_file", "edit_file") or (fn == "read_file" and text.endswith(".py")):
      kinds.append("write analysis code")
    elif fn == "exec" and PY_RUN_RE.search(text) and not READ_RE.search(text):
      kinds.append("run analysis")
    else:
      kinds.append("read inputs")
  for c in ("produce deliverables", "run analysis", "write analysis code", "read inputs"):
    if c in kinds:
      return c
  return "read inputs"


def requests(egress: str) -> tuple[float, list[tuple[float, float, int, int]]]:
  """(t0, [(start, end, bytes_up, bytes_down)]) from an egress log, paired in order."""
  t0, starts, out = None, collections.deque(), []
  for line in open(egress, encoding="utf-8"):
    e = json.loads(line)
    if e["kind"] == "start":
      t0 = e["t"]
    elif e["kind"] == "allowed":
      starts.append(e["t"])
    elif e["kind"] == "closed" and starts:
      out.append((starts.popleft(), e["t"], e.get("bytes_up", 0), e.get("bytes_down", 0)))
  return t0, out


TOOL_LINE_RE = re.compile(r"^(exec|read_file|write_file|edit_file|http) (\{.*)\(([\d.]+)s\)\s*$")


def durations(agent_dir: str, n_calls: int) -> np.ndarray:
  """Durations (s) of the model's tool calls, in order, from the agent log."""
  log = glob.glob(os.path.join(agent_dir, "*.txt"))[0]
  d = []
  for line in open(log, encoding="utf-8", errors="replace"):
    m = TOOL_LINE_RE.match(line)
    if m and not SETUP_RE.search(m.group(2)):
      d.append(float(m.group(3)))
  d = (d + [0.5] * n_calls)[:n_calls]
  return np.array(d)


def align(reqs: list, calls: list[dict], durs: np.ndarray) -> list[str]:
  """Category per request (see align_groups)."""
  return [classify(calls[j:k]) for j, k in align_groups(reqs, calls, durs)]


def align_groups(reqs: list, calls: list[dict], durs: np.ndarray) -> list[tuple[int, int]]:
  """Call index range [j, k) per request: tool calls are split into contiguous groups, one per
  request, so that each group's run time best fits the gap before the next
  request (dynamic programming, squared error)."""
  n, m = len(reqs), len(calls)
  gaps = np.array([max(reqs[i + 1][0] - reqs[i][1], 0.0) for i in range(n - 1)] + [0.0])
  S = np.concatenate([[0.0], np.cumsum(durs)])
  INF = 1e18
  dp = np.full((n + 1, m + 1), INF)
  dp[0, 0] = 0.0
  back = np.zeros((n + 1, m + 1), int)
  jj, kk = np.meshgrid(np.arange(m + 1), np.arange(m + 1))  # kk rows: k, jj cols: j
  valid = jj <= kk
  for i in range(n):
    # each response before the last has at least one call (the model continued)
    err = (gaps[i] - (S[kk] - S[jj])) ** 2 + (0 if i == n - 1 else np.where(kk == jj, 1e6, 0))
    tot = np.where(valid, dp[i][jj] + err, INF)
    back[i + 1] = tot.argmin(1)
    dp[i + 1] = tot.min(1)
  groups, k = [], m
  for i in range(n, 0, -1):
    j = back[i, k]
    groups.append((int(j), int(k)))
    k = j
  groups.reverse()
  return groups


ZIPLIKE = (".zip", ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp")
PDF_DATE_RE = re.compile(rb"/(?:ModDate|CreationDate)\s*\(D:(\d{14})")
IFC_DATE_RE = re.compile(rb"FILE_NAME\s*\([^;]*?'(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)")


def last_write(job: str, t0: float, end: float) -> float | None:
  """Latest write time (s since task start) of the exported deliverables, from
  times stored inside the files (zip/Office entries, PDF dates, IFC header).
  Only times within the run count (input documents carry older ones); the
  container clock is UTC. None if no file carries a usable time."""
  stamps = []
  for f in glob.glob(os.path.join(job, "deliverables/files/**/*"), recursive=True):
    if not os.path.isfile(f):
      continue
    try:
      if f.lower().endswith(ZIPLIKE):
        with zipfile.ZipFile(f) as z:
          stamps += [datetime.datetime(*i.date_time, tzinfo=datetime.timezone.utc).timestamp()
                     for i in z.infolist() if i.date_time[0] > 1980]
      elif f.lower().endswith((".pdf", ".ifc")):
        data = open(f, "rb").read()
        for m in PDF_DATE_RE.findall(data):
          stamps.append(datetime.datetime.strptime(m.decode(), "%Y%m%d%H%M%S").replace(
              tzinfo=datetime.timezone.utc).timestamp())
        for m in IFC_DATE_RE.findall(data):
          stamps.append(datetime.datetime.fromisoformat(m.decode()).replace(
              tzinfo=datetime.timezone.utc).timestamp())
    except (zipfile.BadZipFile, ValueError, OSError):
      continue
  stamps = [x - t0 for x in stamps if t0 - 1 <= x <= t0 + end + 120]
  return max(stamps) if stamps else None


def task_series(job: str) -> dict:
  t = json.load(open(os.path.join(job, "agent/trajectory.json"), encoding="utf-8"))
  fm = t["final_metrics"]
  P, C, O = fm["total_prompt_tokens"], fm["total_cached_tokens"], fm["total_completion_tokens"]
  t0, reqs = requests(os.path.join(job, "agent/egress.log"))
  calls = [tc for s in t["steps"] if s["source"] == "agent" for tc in s.get("tool_calls") or []]
  calls = [tc for tc in calls if not SETUP_RE.search(json.dumps(tc.get("arguments")))
           and not SETUP_RE.search((tc.get("arguments") or {}).get("command") or "")]
  durs = durations(os.path.join(job, "agent"), len(calls))
  n_steps = len(calls)
  cats = align(reqs, calls, durs)
  up = np.array([r[2] for r in reqs], float)
  dn = np.array([r[3] for r in reqs], float)
  delta = np.maximum(np.diff(np.concatenate([[0.0], up])), 0.0)
  prompt = P * up / up.sum()
  uncached = (P - C) * delta / delta.sum()
  cached = np.maximum(prompt - uncached, 0.0)
  out = O * dn / dn.sum()
  cost = uncached * PRICE[0] + cached * PRICE[1] + out * PRICE[2]
  exact = (P - C) * PRICE[0] + C * PRICE[1] + O * PRICE[2]
  cost *= exact / cost.sum()
  end = max(r[1] for r in reqs) - t0
  return {"task": os.path.basename(job.rstrip("/")).split("__")[0], "t0": t0, "reqs": reqs, "cost": cost,
          "cats": cats, "total": exact, "end": end, "last_write": last_write(job, t0, end), "n_steps": n_steps}


DEV_SET = os.path.expanduser("~/ple/eval/dev_set.yaml")


def task_domains() -> dict[str, str]:
  """Task id -> domain (first word), from the kit's dev_set.yaml."""
  out, tid = {}, None
  for line in open(DEV_SET, encoding="utf-8"):
    t = line.strip()
    if t.startswith("- id:"):
      tid = t.split(":", 1)[1].strip()
    elif t.startswith("domain:") and tid:
      out[tid] = t.split(":", 1)[1].strip().split()[0]
  return out


def main() -> None:
  jobs = {}
  if rc.MANIFEST:  # the trials behind a harness's claimed scores
    jobs = {os.path.basename(j.rstrip("/")).split("__")[0]: j for j, _ in rc.manifest_jobs().values()}
  for d in sorted(sys.argv[1:]):
    for job in glob.glob(os.path.join(d, "attempt1/jobs/dev/*/")):
      if os.path.exists(os.path.join(job, "agent/egress.log")) and os.path.exists(
          os.path.join(job, "agent/trajectory.json")):
        jobs[os.path.basename(job.rstrip("/")).split("__")[0]] = job
  series = []
  for _, j in sorted(jobs.items()):
    try:
      series.append(task_series(j))
    except (ValueError, ZeroDivisionError):  # no model request (e.g. provider rate limits)
      print("skipped, no model requests:", j)
  dev = task_domains()
  # trial folder names cut task ids at 32 characters
  doms = {s["task"]: next((d for t, d in dev.items() if t.startswith(s["task"])), "?") for s in series}
  plot(series, rc.SUFFIX, "")
  for dom in sorted({doms.get(s["task"], "?") for s in series}):
    sub = [s for s in series if doms.get(s["task"]) == dom]
    plot(sub, "_" + dom.lower() + rc.SUFFIX, dom)


def plot(series: list[dict], suffix: str, scope: str) -> None:
  """Draws the chart and writes the section table for `series`."""
  N = len(series)
  T = max(s["end"] for s in series)
  nb = int(np.ceil(T / DT)) + 1
  grid = np.arange(nb) * DT / 60  # minutes
  rate = np.zeros((len(series), nb))  # USD per bin
  cat_cost = np.zeros((len(CATS), nb))  # summed over tasks
  for i, s in enumerate(series):
    for (a, b, *_), c, cat in zip(s["reqs"], s["cost"], s["cats"]):
      a, b = a - s["t0"], max(b - s["t0"], a - s["t0"] + 1e-3)
      ia, ib = int(a // DT), int(b // DT)
      w = np.zeros(nb)
      for k in range(ia, ib + 1):
        w[k] = max(0.0, min(b, (k + 1) * DT) - max(a, k * DT))
      w /= w.sum()
      rate[i] += c * w
      cat_cost[CATS.index(cat)] += c * w
  cum = np.cumsum(rate, axis=1)
  mean_cum, min_cum, max_cum = cum.mean(0), cum.min(0), cum.max(0)
  n_active = np.array([(np.array([s["end"] for s in series]) / 60 >= g).sum() for g in grid])
  mean_rate = rate.mean(0) / (DT / 60)  # USD per minute, mean over all tasks
  total_mean = mean_cum[-1]

  # Sections: fixed 5-minute windows; everything after 30 min is one section.
  W = int(300 / DT)
  edges = list(range(0, min(nb, 6 * W), W)) + [nb]
  sections = []
  for a, b in zip(edges[:-1], edges[1:]):
    shares = cat_cost[:, a:b].sum(1)
    sections.append({"dom": CATS[int(shares.argmax())], "a": a, "b": b})
  rows = []
  for sec in sections:
    a, b = sec["a"], min(sec["b"], nb)
    usd = rate[:, a:b].sum(1).mean()
    shares = cat_cost[:, a:b].sum(1)
    shares = shares / shares.sum()
    mix = ", ".join(f"{c} {p:.0%}" for c, p in sorted(zip(CATS, shares), key=lambda x: -x[1]) if p >= 0.1)
    rows.append({"from_min": round(grid[a]), "to_min": round(grid[b - 1] + DT / 60),
                 "main_activity": sec["dom"], "activity_mix_by_cost": mix,
                 "mean_usd": round(float(usd), 3), "pct_of_mean_total": round(float(100 * usd / total_mean), 1),
                 "tasks_still_running_at_start": int(n_active[a])})
  with open(os.path.join(RUNS, f"cost_over_runtime{suffix}.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, list(rows[0]))
    w.writeheader()
    w.writerows(rows)

  fig, (ax, ax2) = plt.subplots(2, 1, figsize=(14, 9.5), sharex=True,
                                gridspec_kw={"height_ratios": [2.2, 1], "hspace": 0.08})
  ax.fill_between(grid, min_cum, max_cum, color="#d4a017", alpha=0.18, lw=0, label=f"min - max over {N} tasks")
  std_cum = cum.std(0)
  ax.fill_between(grid, np.maximum(mean_cum - std_cum, 0), mean_cum + std_cum, color="#d4a017", alpha=0.35, lw=0,
                  label=f"mean ± 1 std (final ±${std_cum[-1]:.2f})")
  ax.plot(grid, mean_cum, color="#8a6500", lw=2.4, label=f"mean (final ${total_mean:.2f})")
  ax.plot(grid, min_cum, color="#d4a017", lw=0.8, ls=":")
  ax.plot(grid, max_cum, color="#d4a017", lw=0.8, ls=":")
  HARD_USD = 4.0
  ax.axhline(HARD_USD, color="#991753", lw=1, ls="--", zorder=4)
  over = max_cum.max() > HARD_USD
  ax.text(grid[-1] * 0.56, HARD_USD - 0.08, f"hard limit ${HARD_USD:.2f}" + (f": the model step running when it is reached\nstill finishes, so a task can end slightly above (max ${max_cum.max():.2f})" if over else ""),
          ha="left", va="top", fontsize=8, color="#991753", bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5), zorder=6)
  ymax = max(max_cum.max(), HARD_USD) * 1.18
  for j, (sec, row) in enumerate(zip(sections, rows)):
    x0, x1 = grid[sec["a"]], grid[min(sec["b"], nb) - 1] + DT / 60
    c = "#555"
    for a_ in (ax, ax2):
      a_.axvline(x0, color="#bbb", lw=0.8, ls="--")
    y = ymax * (1.02 if j % 2 == 0 else 0.84)
    ax.annotate("", xy=(x1, y), xytext=(x0, y), arrowprops=dict(arrowstyle="|-|", color=c, lw=1.4, shrinkA=0, shrinkB=0))
    per_min = row["mean_usd"] / (x1 - x0)
    ax.text((x0 + x1) / 2, y + ymax * 0.035,
            f"{row['from_min']}-{row['to_min']} min\n${row['mean_usd']:.2f} = {row['pct_of_mean_total']:.0f}% of total\n"
            f"${per_min:.3f} per min", ha="center", va="bottom", fontsize=7.8, color=c, linespacing=1.15,
            bbox=dict(fc="white", ec="none", alpha=0.85, pad=1.5), zorder=6)
  ax.set_ylim(0, ymax * 1.24)
  ax.set_ylabel("cumulative cost per task (US$)")
  ax.spines[["top", "right"]].set_visible(False)
  ax.set_title(f"{rc.LABEL} + Gemini 4 Hydrogen, {(scope + ' engineering, ') if scope else ''}{N} PLE dev tasks: cost over runtime", fontsize=13, fontweight="bold")

  per_min = cat_cost / len(series) / (DT / 60)
  share = cat_cost.sum(1) / cat_cost.sum()
  ax2.stackplot(grid, per_min, colors=[CAT_COLORS[c] for c in CATS], alpha=0.85,
                labels=[f"{c} ({p:.0%} of cost)" for c, p in zip(CATS, share)], lw=0)
  print("activity shares of total cost:", {c: round(float(p), 3) for c, p in zip(CATS, share)})
  ax2.plot(grid, mean_rate, color="k", lw=0.8)
  ax2b = ax2.twinx()
  ax2b.plot(grid, n_active, color="#555", lw=1, ls="--")
  ax2b.set_ylabel("tasks still running", color="#555")
  ax2b.set_ylim(0, len(series) * 1.05)
  ax2b.spines[["top"]].set_visible(False)
  ax2.set_ylabel(f"cost per minute\n(US$, mean over {N} tasks)")
  ax2.set_xlabel("runtime (min since task start)")
  ax2.legend(loc="upper right", fontsize=8, frameon=False, ncol=3)
  ax2.spines[["top", "right"]].set_visible(False)
  ax2.set_xlim(0, grid[-1])
  # Mean time until the final answer (end of each task's last model response) and
  # mean time of the last deliverable write; described in the legend.
  ends = np.array([s["end"] for s in series]) / 60
  t_mean, t_med = ends.mean(), np.median(ends)
  k_mean = min(int(t_mean * 60 / DT), nb - 1)
  for a_ in (ax, ax2):
    a_.axvline(t_mean, color="k", lw=1.8, zorder=5)
  ax.plot([], [], color="k", lw=1.8, label=f"mean result response time {t_mean:.1f} min\n(median {t_med:.1f}, max {ends.max():.0f}; "
          f"mean cost by then ${mean_cum[k_mean]:.2f})")
  lw_ = np.array([s["last_write"] for s in series if s["last_write"] is not None]) / 60
  if len(lw_):
    t_lw = lw_.mean()
    gap = np.mean([(s["end"] - s["last_write"]) / 60 for s in series if s["last_write"] is not None])
    for a_ in (ax, ax2):
      a_.axvline(t_lw, color="#00644b", lw=1.8, ls="-.", zorder=5)
    ax.plot([], [], color="#00644b", lw=1.8, ls="-.",
            label=f"mean time of the last deliverable write {t_lw:.1f} min\n(median {np.median(lw_):.1f}; {len(lw_)} of {N} "
            f"tasks with a time stamp;\nfinal answer {gap:.1f} min later on those tasks)")
  ax.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor="white", edgecolor="#ccc", framealpha=0.92)
  fig.text(0.5, 0.005, "Per-request cost estimated from request sizes in the egress log (each task's total exact from its "
           "token counts, Hydrogen list price incl. cached reads). Activity = kind of tool call the model returned in that "
           "request. Finished tasks keep their final cost in the band and add 0 to the per-minute mean.",
           ha="center", fontsize=8, color="#555", wrap=True)
  out = os.path.join(HERE, f"cost_over_runtime{suffix}.png")
  fig.savefig(out, dpi=150, bbox_inches="tight")
  for r in rows:
    print(r)
  print(f"tasks {len(series)}, mean total ${total_mean:.2f} -> {out}")


if __name__ == "__main__":
  main()
