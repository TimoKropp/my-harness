"""Tool-call and token statistics from PLE run trajectories.

Usage:
  trajectory_stats.py [--csv OUT.csv] [--examples N] RUN_DIR [RUN_DIR ...]

RUN_DIR is a kit run directory (ple/runs/<name>-<ts>); every task in it with an
agent/trajectory.json is reported. For each task it counts:

- tool calls by kind, excluding the harness's own setup calls (files under
  /opt/harness, the .pth file, the wheel install, the module probe);
- failed calls by category: missing module, wrong path, Python exception,
  syntax/quoting error, timeout, other non-zero exit. A read_file that fails
  because the file does not exist and is followed by a write_file to the same
  path is OpenCode's read-before-write probe, counted as "probe", not a failure;
- inline Python (python3 -c / heredoc) vs. Python files run;
- raw document parsing in the model's commands (pypdf/fitz/pdfplumber/docx on
  the originals) vs. reads of the extracted text in /tmp/doc_extract;
- tokens (prompt, cached, completion), prompt tokens per step, and list-price
  cost for the model named in the trajectory;
- the step of the first write into output/ (first deliverable);
- the score from the verifier, if present.

With --examples N, prints up to N example outputs of failed calls per category.
"""
from __future__ import annotations

import argparse
import collections
import csv
import glob
import json
import os
import re
import sys

# USD per token: input, cached input, output (LiteLLM price table, as used by
# the kit's model proxy).
PRICES = {
    "gemini-3.8-flash": (7.5e-7, 7.5e-8, 3.75e-6),
    "gemini-4-hydrogen": (1.5e-6, 7.5e-8, 7.5e-6),
    "gemini-4-carbon": (2e-6, 1e-7, 1e-5),
    "gemini-4-neon": (3e-6, 1.5e-7, 1.5e-5),
}
SETUP_RE = re.compile(
    r"/opt/harness/|harness_paths\.pth|site\.getsitepackages|^cd / && python3 -c 'import deliver'$"
    r"|importlib\.import_module\(m\)|pip install --no-index")
INLINE_RE = re.compile(r"python3?\s+(-c\b|-\s*<<)")
FILE_RUN_RE = re.compile(r"python3?\s+[\w./-]+\.py\b")
RAW_DOC_RE = re.compile(r"\b(pypdf|fitz|pymupdf|pdfplumber|PdfReader|pdftotext|docx\.Document|openpyxl\.load_workbook|ezdxf\.readfile)\b")
EXTRACT_RE = re.compile(r"/tmp/doc_extract")
OUTPUT_RE = re.compile(r"/output/|submission\.zip")
CATEGORIES = [
    ("missing_module", re.compile(r"ModuleNotFoundError|No module named|ImportError")),
    ("syntax_or_quoting", re.compile(r"SyntaxError|IndentationError|unexpected EOF|unterminated|syntax error")),
    ("timeout", re.compile(r"timed out|TimeoutExpired|timeout after", re.I)),
    ("wrong_path", re.compile(r"No such file or directory|cannot access|not found|could not read")),
    ("python_exception", re.compile(r"Traceback|Error:")),
]


def failed(content: str) -> bool:
  if content.startswith("error:"):
    return True
  m = re.match(r"exit_code=(-?\d+)", content)
  return bool(m and m.group(1) != "0")


def category(content: str) -> str:
  for name, rx in CATEGORIES:
    if rx.search(content):
      return name
  return "other_exit"


def call_text(tc: dict) -> str:
  a = tc.get("arguments") or {}
  return a.get("command") or a.get("path") or json.dumps(a)


def task_stats(traj_path: str, n_examples: int) -> dict:
  t = json.load(open(traj_path, encoding="utf-8"))
  model = (t.get("agent") or {}).get("model_name", "?")
  calls = []  # (step, function, text, content)
  for s in t["steps"]:
    results = {r.get("source_call_id"): r.get("content", "")
               for r in (s.get("observation") or {}).get("results", [])}
    for tc in s.get("tool_calls") or []:
      content = results.get(tc.get("tool_call_id"), "")
      if not isinstance(content, str):
        content = json.dumps(content)
      calls.append((s["step_id"], tc["function_name"], call_text(tc), content))

  model_calls = [c for c in calls if not SETUP_RE.search(c[2])]
  kinds = collections.Counter(c[1] for c in model_calls)
  fails = collections.Counter()
  examples = collections.defaultdict(list)
  probes = 0
  for i, (step, fn, text, content) in enumerate(model_calls):
    if not failed(content):
      continue
    if fn == "read_file" and "no such file" in content and any(
        c[1] == "write_file" and c[2] == text for c in model_calls[i + 1:i + 3]):
      probes += 1
      continue
    cat = category(content)
    fails[cat] += 1
    if len(examples[cat]) < n_examples:
      examples[cat].append((step, text[:160].replace("\n", " | "), content[:300].replace("\n", " | ")))

  execs = [c for c in model_calls if c[1] == "exec"]
  first_out = next((c[0] for c in model_calls
                    if c[1] in ("write_file", "exec") and OUTPUT_RE.search(c[2])), None)
  fm = t.get("final_metrics") or {}
  prompt = fm.get("total_prompt_tokens") or 0
  cached = fm.get("total_cached_tokens") or 0
  out = fm.get("total_completion_tokens") or 0
  steps = fm.get("total_steps") or len(t["steps"])
  pin, pcache, pout = PRICES.get(model, (0, 0, 0))
  cost = (prompt - cached) * pin + cached * pcache + out * pout

  job = os.path.dirname(os.path.dirname(traj_path))
  score = None
  for g in ("verifier/grade.json", "result.json"):
    p = os.path.join(job, g)
    if os.path.exists(p):
      d = json.load(open(p, encoding="utf-8"))
      score = d.get("score")
      if score is None:
        score = ((d.get("verifier_result") or {}).get("rewards") or {}).get("reward")
      if score is not None:
        break

  n = len(model_calls)
  nfail = sum(fails.values())
  return {
      "task": os.path.basename(job).split("__")[0],
      "model": model,
      "score": score,
      "steps": steps,
      "tool_calls": n,
      "exec": kinds["exec"],
      "read_file": kinds["read_file"],
      "write_file": kinds["write_file"],
      "other_calls": n - kinds["exec"] - kinds["read_file"] - kinds["write_file"],
      "failed": nfail,
      "failed_pct": round(100 * nfail / n, 1) if n else 0,
      **{f"fail_{name}": fails[name] for name, _ in CATEGORIES},
      "fail_other_exit": fails["other_exit"],
      "write_probes": probes,
      "inline_python": sum(bool(INLINE_RE.search(c[2])) for c in execs),
      "python_files_run": sum(bool(FILE_RUN_RE.search(c[2])) for c in execs),
      "raw_doc_parsing": sum(bool(RAW_DOC_RE.search(c[2])) for c in execs),
      "extract_reads": sum(bool(EXTRACT_RE.search(c[2])) for c in model_calls),
      "first_output_step": first_out,
      "prompt_tokens": prompt,
      "cached_tokens": cached,
      "completion_tokens": out,
      "cache_pct": round(100 * cached / prompt, 1) if prompt else 0,
      "prompt_tokens_per_step": round(prompt / steps) if steps else 0,
      "cost_usd": round(cost, 2),
      "_examples": examples,
  }


def main() -> None:
  ap = argparse.ArgumentParser()
  ap.add_argument("runs", nargs="+")
  ap.add_argument("--csv")
  ap.add_argument("--examples", type=int, default=0)
  a = ap.parse_args()
  rows = []
  for run in a.runs:
    for tp in sorted(glob.glob(os.path.join(run, "attempt*/jobs/*/*/agent/trajectory.json"))):
      r = task_stats(tp, a.examples)
      r = {"run": os.path.basename(os.path.normpath(run)), **r}
      rows.append(r)
      if a.examples:
        for cat, ex in r["_examples"].items():
          for step, text, content in ex:
            print(f"[{r['run']} {r['task']} step {step}] {cat}\n  call: {text}\n  out:  {content}\n")
  cols = [k for k in rows[0] if not k.startswith("_")] if rows else []
  w = csv.DictWriter(open(a.csv, "w", newline="") if a.csv else sys.stdout, cols, extrasaction="ignore")
  w.writeheader()
  w.writerows(rows)


if __name__ == "__main__":
  main()
