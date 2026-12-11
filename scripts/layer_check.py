"""Do the four layers work the same on other models? Same per-layer measures for every model pair.

Pairs (our harness vs baseline wrapper, same tasks):
  Hydrogen: the trials behind both artifacts manifests (27 tasks both scored)
  Gemma 4 26B, gpt-oss-120b: the --no-export runs in ~/ple/runs (24 tasks)

Per trial:
  setup     prepare_ok: the harness could write its tools to /opt/harness (document extraction, deliver.py,
            project folder on the path). Some task images do not allow it; the harness then runs without them.
  layer 1   raw_doc_parsing (commands opening the originals with pypdf/fitz/openpyxl/ezdxf/...),
            extract_reads (reads of the extracted text), share of cost spent reading inputs
  layer 2   inline_python_runs, py_files_written, params_py (params.py written), deliver_used,
            first deliverable (% of runtime), pct_never_printed (final numbers never seen in tool output)
  layer 3   long_cmds (>= 120 s, the slow note fires on each), long_min, repeat_notes (the <repeat> note,
            recomputed from the tool outputs with the harness's rule, at most 5), time_notes (50 %/75 % of
            the 3000 s soft limit reached)
  layer 4   final_answer, continue_rounds, end (from collect_gemma.ending)

Writes runs/layer_check.csv and prints the per-layer summary per model and harness, our harness split by
prepare_ok. Usage: uv run --no-project --with matplotlib --with numpy --with pypdf python scripts/layer_check.py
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
import compare_plain as cp  # noqa: E402
import cost_over_runtime as cor  # noqa: E402
from collect_gemma import ending  # noqa: E402
from trajectory_stats import RAW_DOC_RE, EXTRACT_RE, SETUP_RE  # noqa: E402

RUNS = os.path.expanduser("~/ple/runs")
PRICES = {"hydrogen": (1.5e-6, 7.5e-8, 7.5e-6), "gemma": (1.5e-7, 1.5e-8, 6e-7), "gpt-oss": (9e-8, 9e-8, 3.6e-7)}
PAIRS = {
    "gemma": {"our harness": "opencode-gemma-20261210-151859", "baseline wrapper": "opencode-plain-gemma-20261210-151902"},
    "gpt-oss": {"our harness": "opencode-gptoss-20261210-131304", "baseline wrapper": "opencode-plain-gptoss-20261210-131307"},
}
MANIFESTS = {"our harness": cp.DEFAULT["submission"], "baseline wrapper": cp.DEFAULT["plain opencode"]}
SOFT_SEC = 3000


def hydrogen_jobs():
  m = {h: json.load(open(p))["tasks"] for h, p in MANIFESTS.items()}
  common = sorted(set(m["our harness"]) & set(m["baseline wrapper"]))
  for h, tasks in m.items():
    for t in common:
      j = cp.job_dir(tasks[t]["run"], tasks[t]["trial"])
      if j:
        yield h, t, tasks[t]["reward"], j


def run_jobs(model):
  for h, run in PAIRS[model].items():
    for j in sorted(glob.glob(os.path.join(RUNS, run, "attempt*/jobs/dev/*/"))):
      if os.path.exists(os.path.join(j, "result.json")):
        d = json.load(open(os.path.join(j, "result.json")))
        r = ((d.get("verifier_result") or {}).get("rewards") or {}).get("reward") or 0.0
        yield h, re.sub(r"__.*", "", os.path.basename(j.rstrip("/"))), r, j


def repeat_notes(calls) -> int:
  """task_mcp.repeated_output_note on the recorded exec outputs."""
  seen, n = [], 0
  for cmd, out in calls:
    lines = tuple(l.strip() for l in out.splitlines() if l.strip())[:5]
    if len(lines) < 5 or sum(map(len, lines)) < 120:
      continue
    if any(h == lines and c != cmd for c, h in seen) and n < 5:
      n += 1
    seen.append((cmd, lines))
  return n


def extra(job: str) -> dict:
  log = glob.glob(os.path.join(job, "agent/*.txt"))[0]
  text = open(log, errors="replace").read()
  t = json.load(open(os.path.join(job, "agent/trajectory.json"), encoding="utf-8"))
  calls = []
  for s in t["steps"]:
    obs = s.get("observation") or {}
    res = {r.get("source_call_id"): r.get("content", "") for r in (obs.get("results", []) if isinstance(obs, dict) else [])}
    for tc in s.get("tool_calls") or []:
      a = tc.get("arguments") or {}
      txt = a.get("command") or a.get("path") or ""
      if SETUP_RE.search(json.dumps(a)) or SETUP_RE.search(txt):
        continue
      c = res.get(tc.get("tool_call_id"), "")
      calls.append((tc["function_name"], txt, c if isinstance(c, str) else json.dumps(c)))
  durs = [float(m.group(3)) for m in map(cor.TOOL_LINE_RE.match, text.splitlines())
          if m and m.group(1) == "exec" and not SETUP_RE.search(m.group(2))]
  long = [d for d in durs if d >= 120]
  # first call that writes a file the run delivered (by file name), as % of the model's tool calls
  names = {os.path.basename(f) for f in glob.glob(os.path.join(job, "deliverables/**"), recursive=True)
           if os.path.isfile(f) and os.path.basename(f) not in ("capture.json", "final_message.md")}
  names |= {"submission.zip"} if names else set()
  first = next((i for i, (f, x, _) in enumerate(calls)
                if (f in ("write_file", "edit_file") and os.path.basename(x) in names)
                or (f == "exec" and not cor.READ_RE.search(x) and any(n in x for n in names))), None)
  b = cp.budget(job)
  res = [l for l in text.splitlines() if l.startswith('{"type": "result"')]
  return {
      "prepare_ok": "prepare: wheel install failed" not in text,
      "raw_doc_parsing": sum(bool(RAW_DOC_RE.search(x)) for f, x, _ in calls if f == "exec"),
      "extract_reads": sum(bool(EXTRACT_RE.search(x)) for _, x, _ in calls),
      "params_py": any(f in ("write_file", "edit_file") and x.endswith("params.py") for f, x, _ in calls),
      "deliver_used": any(re.search(r"\bimport deliver\b|from deliver import|deliver\.py", x) for f, x, _ in calls if f in ("exec", "write_file", "edit_file")),
      "deliverable_files": len(names),
      "first_deliv_pct_calls": round(100 * first / len(calls), 1) if first is not None and calls else None,
      "long_cmds": len(long), "long_min": round(sum(long) / 60, 1),
      "repeat_notes": repeat_notes([(x, c) for f, x, c in calls if f == "exec"]),
      "time_notes": sum(b.get("elapsed_sec", 0) >= m * SOFT_SEC for m in (0.5, 0.75)),
      "end": ending(text, res[-1] if res else "", job),
  }


def main() -> None:
  rows = []
  for model in ("hydrogen", "gemma", "gpt-oss"):
    cor.PRICE = PRICES[model]
    jobs = hydrogen_jobs() if model == "hydrogen" else run_jobs(model)
    for h, task, reward, job in jobs:
      try:
        r, _ = cp.row(h, task, reward, job)
      except (KeyError, ValueError, ZeroDivisionError, IndexError):  # no token totals or no requests logged
        b = cp.budget(job)
        r = {"harness": h, "task": task, "score": reward, "cost_usd": round(b.get("usd", 0.0), 3),
             "minutes": round(b.get("elapsed_sec", 0.0) / 60, 1), "tool_calls": b.get("tool_calls", 0),
             "final_answer": cp.final_answer(job), "continue_rounds": b.get("continue_rounds"),
             "no_model_response": b.get("tool_calls", 0) == 0 and b.get("usd", 0) == 0, **cp.call_stats(job)}
      if r.get("no_model_response"):
        continue
      r = {"model": model, **r, **extra(job)}
      rows.append(r)
  keys = list(dict.fromkeys(k for r in rows for k in r))
  with open(os.path.join(ROOT, "runs/layer_check.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, keys)
    w.writeheader()
    w.writerows(rows)
  cols = [("n", None), ("score", "score"), ("prep ok", "prepare_ok"),
          ("L1 raw parse", "raw_doc_parsing"), ("L1 extract reads", "extract_reads"),
          ("L1 cost% read", "share read inputs"),
          ("L2 inline py", "inline_python_runs"), ("L2 py files", "py_files_written"),
          ("L2 params.py", "params_py"), ("L2 deliver", "deliver_used"),
          ("L2 1st deliv %", "first_deliv_pct_calls"), ("files", "deliverable_files"), ("L2 never printed %", "pct_never_printed"),
          ("L3 >=120s", "long_cmds"), ("L3 min", "long_min"), ("L3 repeat notes", "repeat_notes"),
          ("L3 time notes", "time_notes"), ("L4 answer", "final_answer"), ("L4 cont", "continue_rounds"),
          ("calls", "tool_calls"), ("$", "cost_usd")]
  print("group".ljust(34) + "".join(c.rjust(10) for c, _ in cols[:1]) + "".join(c[:12].rjust(13) for c, _ in cols[1:]))
  for model in ("hydrogen", "gemma", "gpt-oss"):
    failed = {r["task"] for r in rows if r["model"] == model and r["harness"] == "our harness" and not r["prepare_ok"]}
    for label, sel in [("baseline, tasks prepare ok", lambda r: r["harness"] == "baseline wrapper" and r["task"] not in failed),
                       ("baseline, tasks prepare failed", lambda r: r["harness"] == "baseline wrapper" and r["task"] in failed),("baseline wrapper", lambda r: r["harness"] == "baseline wrapper"),
                       ("ours", lambda r: r["harness"] == "our harness"),
                       ("ours, prepare ok", lambda r: r["harness"] == "our harness" and r["prepare_ok"]),
                       ("ours, prepare failed", lambda r: r["harness"] == "our harness" and not r["prepare_ok"])]:
      g = [r for r in rows if r["model"] == model and sel(r)]
      if not g:
        continue
      out = f"{model} {label}".ljust(34) + str(len(g)).rjust(10)
      for _, k in cols[1:]:
        v = [float(r[k]) for r in g if r.get(k) not in (None, "")]
        m = np.mean(v) if v else float("nan")
        if k in ("share read inputs", "first deliverable (% of runtime)", "prepare_ok", "params_py",
                 "deliver_used", "final_answer"):
          m *= 100
        out += f"{m:13.2f}" if k in ("score",) else f"{m:13.1f}"
      print(out)


if __name__ == "__main__":
  main()
