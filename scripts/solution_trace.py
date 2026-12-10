"""When did the numbers in the final deliverable first appear during the run?

Compares each task's final deliverables with the intermediate outputs of the run (the text every tool
call returned: script output, printed tables, files read back). For every number in the deliverables
it finds the first tool output that already contained it (matched to 3 significant digits) and the
activity of that step (classification of runs/charts/cost_over_runtime.py):

  - first seen in a "read inputs" output  -> input value carried over (given data)
  - first seen in an analysis/deliverable output -> computed result; its time is when the
    final answer for that value existed for the first time
  - never seen in any output -> computed only inside the deliverable script, or typed by the model

For computed values it also counts the analysis outputs *after* their first appearance that printed a
different value in the same printed context (same label text in front of the number): these are
intermediate solutions that the run later replaced, i.e. revisions that changed a result.

Usage: solution_trace.py <kit run dir>...  (same dirs as cost_over_runtime.py)
Writes runs/solution_trace.csv and runs/charts/solution_trace.png.
"""
import csv
import glob
import io
import json
import os
import re
import sys
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "runs/charts"))
import cost_over_runtime as cor
import run_config as rc  # noqa: E402

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.rcParams["text.parse_math"] = False
HARNESS_ZEROS = rc.zeros({"division-26-specifications", "data-hall-mep-routing", "data-hall-mep-routing-offset"})
NUM_RE = re.compile(r"(?<![\w.])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+\.\d+|-?\d{4,})(?![\w])")
LABEL_RE = re.compile(r"([A-Za-z_][\w ()/%-]{2,40}?)\s*[:=]\s*$")
TEXT_EXT = (".md", ".txt", ".json", ".csv", ".sql", ".eml", ".log", ".py", ".whiteboard", ".tsv", ".html", ".xml")  # geometry (dxf/ifc/svg) left out: coordinates are not results
ZIP_EXT = (".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".odg")


def key(tok: str) -> str | None:
  """Number token -> match key (3 significant digits), or None for numbers too plain to trace."""
  t = tok.replace(",", "")
  try:
    v = float(t)
  except ValueError:
    return None
  if "." not in t:
    if 1900 <= abs(v) <= 2100 or abs(v) < 1000:  # years, small counts
      return None
  digits = re.sub(r"^[-0.]+", "", t.replace(".", ""))
  if len(digits.rstrip("0")) < 3 and "." in t:  # 0.5, 1.25 -> too common
    return None
  if v == 0:
    return None
  return f"{abs(v):.3g}"


def numbers(text: str) -> set[str]:
  return {k for k in (key(m) for m in NUM_RE.findall(text)) if k}


def labelled(text: str) -> dict[str, str]:
  """label -> number key for 'label: number' / 'label = number' lines."""
  out = {}
  for m in NUM_RE.finditer(text):
    lm = LABEL_RE.search(text[max(0, m.start() - 45):m.start()])
    k = key(m.group(1))
    if lm and k:
      out[lm.group(1).strip().lower()] = k
  return out


def file_text(name: str, data: bytes, depth: int = 0) -> str:
  """Text of one deliverable file (also files inside zip submissions)."""
  low = name.lower()
  try:
    if low.endswith(TEXT_EXT):
      return data.decode("utf-8", "replace")
    if low.endswith(ZIP_EXT):
      with zipfile.ZipFile(io.BytesIO(data)) as z:
        parts = [z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".xml")]
      return re.sub(r"<[^>]+>", " ", " ".join(parts))
    if low.endswith(".pdf"):
      from pypdf import PdfReader
      return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(data)).pages)
    if low.endswith(".zip") and depth < 2:
      with zipfile.ZipFile(io.BytesIO(data)) as z:
        return "\n".join(file_text(n, z.read(n), depth + 1) for n in z.namelist() if not n.endswith("/"))
  except Exception:  # noqa: BLE001 - unreadable deliverable: skip
    return ""
  return ""


def deliverable_numbers(job: str) -> set[str]:
  nums = set()
  for p in glob.glob(os.path.join(job, "deliverables/files/**/*"), recursive=True):
    if os.path.isfile(p):
      nums |= numbers(file_text(p, open(p, "rb").read()))
  return nums


def trace(job: str, finals: set[str]) -> dict:
  t = json.load(open(os.path.join(job, "agent/trajectory.json"), encoding="utf-8"))
  calls = []
  for s in t["steps"]:
    if s["source"] != "agent":
      continue
    obs = s.get("observation") or {}
    if isinstance(obs, str):
      try:
        obs = json.loads(obs.replace("'", '"'))
      except ValueError:
        obs = {}
    res = {r.get("source_call_id"): r.get("content", "") for r in obs.get("results", [])}
    for tc in s.get("tool_calls") or []:
      if cor.SETUP_RE.search(json.dumps(tc.get("arguments"))):
        continue
      c = res.get(tc.get("tool_call_id"), "")
      calls.append({**tc, "_out": c if isinstance(c, str) else json.dumps(c)})
  t0, reqs = cor.requests(os.path.join(job, "agent/egress.log"))
  durs = cor.durations(os.path.join(job, "agent"), len(calls))
  groups = cor.align_groups(reqs, calls, durs)
  end = max(r[1] for r in reqs) - t0
  first = {}  # key -> (time s, activity)
  label_hist = {}  # label -> list of keys printed by analysis outputs, in order
  changed = set()
  for i, (j, k) in enumerate(groups):
    act = cor.classify(calls[j:k])
    tt = reqs[i][1] - t0
    for idx in range(j, k):
      tt += durs[idx]
      out = calls[idx]["_out"]
      for n in numbers(out) & finals:
        first.setdefault(n, (tt, act))
      if act in ("run analysis", "produce deliverables"):
        for lab, n in labelled(out).items():
          h = label_hist.setdefault(lab, [])
          if h and h[-1] != n:
            changed.add(lab)
          h.append(n)
  # labels whose final printed value is in the deliverable and that changed on the way
  changed_final = {lab for lab in changed if label_hist[lab][-1] in finals}
  return {"history": {lab: list(dict.fromkeys(label_hist[lab])) for lab in sorted(changed_final)}, "first": first, "end": end, "changed": changed, "changed_final": changed_final,
          "labels": {lab for lab, h in label_hist.items() if h[-1] in finals}}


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
  rows, curves = [], {}
  for short, job in sorted(jobs.items()):
    task = next((t for t in scores if t.startswith(short)), None)
    if task is None:
      continue
    finals = deliverable_numbers(job)
    tr = trace(job, finals)
    end = tr["end"]
    inp = {n for n, (_, a) in tr["first"].items() if a == "read inputs"}
    comp = {n: tt for n, (tt, a) in tr["first"].items() if a != "read inputs"}
    never = finals - set(tr["first"])
    ts = np.sort(np.array(list(comp.values())) / end) if comp else np.array([])
    by_act = {a: sum(1 for n, (_, aa) in tr["first"].items() if aa == a) for a in cor.CATS[1:4]}
    row = {"task": task, "domain": scores[task][1], "score": scores[task][0], "final_numbers": len(finals),
           "from_inputs": len(inp), "computed_in_run": len(comp), "never_in_output": len(never),
           "computed_first_seen_in_" + "_".join(cor.CATS[2].split()): by_act["run analysis"],
           "computed_first_seen_in_write_code_step": by_act["write analysis code"],
           "computed_first_seen_in_deliverable_step": by_act["produce deliverables"],
           "t50_computed_pct": round(100 * float(np.median(ts)), 1) if len(ts) else None,
           "t90_computed_pct": round(100 * float(np.quantile(ts, 0.9)), 1) if len(ts) else None,
           "computed_after_75pct": int((ts > 0.75).sum()),
           "share_never_in_output_pct": round(100 * len(never) / len(finals), 1) if finals else None,
           "share_computed_after_75pct": round(100 * float((ts > 0.75).mean()), 1) if len(ts) else None,
           "labelled_final_results": len(tr["labels"]),
           "labelled_results_changed_on_the_way": len(tr["changed_final"]),
           "minutes": round(end / 60, 1)}
    rows.append(row)
    curves[task] = (ts, scores[task][0])
    print(f"{task[:34]:34s} s={row['score']:.2f} final={len(finals):4d} in={len(inp):3d} comp={len(comp):3d} "
          f"never={len(never):3d} t50={row['t50_computed_pct']} t90={row['t90_computed_pct']} "
          f"changed={row['labelled_results_changed_on_the_way']}/{row['labelled_final_results']}")
    if os.environ.get("SHOW_CHANGES"):
      for lab, h in tr["history"].items():
        print(f"    changed: {lab!r}: " + " -> ".join(h))
  with open(os.path.join(ROOT, f"runs/solution_trace{rc.SUFFIX}.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
  summarize(rows)
  plot(rows, curves)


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


def summarize(rows) -> None:
  clean = [r for r in rows if r["task"] not in HARNESS_ZEROS and r["t50_computed_pct"] is not None]
  tot = {k: sum(r[k] for r in rows) for k in ("final_numbers", "from_inputs", "computed_in_run", "never_in_output")}
  print("\ntotals", tot)
  med = np.median([r["score"] for r in clean])
  for k in ("t50_computed_pct", "t90_computed_pct", "share_computed_after_75pct", "share_never_in_output_pct",
            "labelled_results_changed_on_the_way"):
    x = [r[k] for r in clean]
    y = [r["score"] for r in clean]
    hi = np.mean([r[k] for r in clean if r["score"] > med])
    lo = np.mean([r[k] for r in clean if r["score"] <= med])
    print(f"{k:40s} rho={spearman(x, y):+.2f}  top {hi:.1f} / bottom {lo:.1f}")


def plot(rows, curves) -> None:
  clean = {t: c for t, c in curves.items() if t not in HARNESS_ZEROS and len(c[0])}
  med = np.median([c[1] for c in clean.values()])
  grid = np.linspace(0, 1, 101)
  fig, (ax, ax2) = plt.subplots(1, 2, figsize=(15, 7.5), gridspec_kw={"width_ratios": [1.2, 1]})
  for t, (ts, s) in clean.items():
    y = np.searchsorted(ts, grid, side="right") / len(ts)
    ax.plot(100 * grid, 100 * y, color="#00644b" if s > med else "#991753", alpha=0.25, lw=1)
  for grp, col, lab in ((lambda s: s > med, "#00644b", f"top half (score > {med:.2f})"),
                        (lambda s: s <= med, "#991753", "bottom half")):
    ys = [np.searchsorted(ts, grid, side="right") / len(ts) for ts, s in clean.values() if grp(s)]
    ax.plot(100 * grid, 100 * np.mean(ys, 0), color=col, lw=3, label=f"{lab}, mean of {len(ys)} tasks")
  ax.set_xlabel("share of each task's runtime (%)")
  ax.set_ylabel("final computed values already printed (%)")
  ax.set_title("When did the final results first appear in a tool output?\n"
               "(numbers in the deliverables, first seen in an analysis/deliverable step)", fontsize=10.5)
  ax.legend(frameon=False, fontsize=9, loc="upper left")
  ax.grid(alpha=0.3)
  for sp in ("top", "right"):
    ax.spines[sp].set_visible(False)
  # where final numbers come from, per task, sorted by score
  rs = sorted([r for r in rows if r["final_numbers"]], key=lambda r: -r["score"])
  x = np.arange(len(rs))
  parts = [("from_inputs", "#2896af", "from inputs (read)"), ("computed_in_run", "#dca31c", "computed, printed in the run"),
           ("never_in_output", "#8a94a6", "never printed (made in deliverable script / typed)")]
  bottom = np.zeros(len(rs))
  for k, c, lab in parts:
    v = np.array([r[k] / r["final_numbers"] for r in rs])
    ax2.bar(x, 100 * v, bottom=100 * bottom, color=c, label=lab, width=0.8)
    bottom += v
  ax2.plot(x, [100 * r["score"] for r in rs], "k.", ms=8, label="task score x 100")
  ax2.set_xticks(x)
  ax2.set_xticklabels([r["task"][:22] for r in rs], rotation=75, ha="right", fontsize=7)
  ax2.set_ylabel("share of numbers in the final deliverables (%)")
  ax2.set_title("Origin of the numbers in the final deliverables (tasks sorted by score)", fontsize=10.5)
  ax2.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.5), ncol=2)
  for sp in ("top", "right"):
    ax2.spines[sp].set_visible(False)
  fig.suptitle(f"{rc.LABEL} + Gemini 4 Hydrogen, PLE dev tasks: final deliverables vs. intermediate outputs",
               fontsize=13, fontweight="bold")
  fig.tight_layout()
  out = os.path.join(ROOT, f"runs/charts/solution_trace{rc.SUFFIX}.png")
  fig.savefig(out, dpi=150, bbox_inches="tight")
  print("->", out)


if __name__ == "__main__":
  main()
