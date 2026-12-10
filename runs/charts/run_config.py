"""Which run the charts describe, so the same scripts draw them for another harness.

Environment (all optional; without them the scripts describe our opencode extension as before):
  MANIFEST       artifacts manifest.json of the run: its trials are the jobs, its rewards the scores
  HARNESS_LABEL  harness name in chart titles (default "Our opencode extension")
  OUT_SUFFIX     appended to output file names, e.g. "_plain"
  ZEROS          comma-separated tasks whose 0 is a harness failure (no answer / no model response)
"""
from __future__ import annotations

import glob
import json
import os

MANIFEST = os.environ.get("MANIFEST")
LABEL = os.environ.get("HARNESS_LABEL", "Our opencode extension")
SUFFIX = os.environ.get("OUT_SUFFIX", "")
RUNS = os.path.expanduser("~/ple/runs")
DEV_SET = os.path.expanduser("~/ple/eval/dev_set.yaml")


def zeros(default: set[str]) -> set[str]:
  z = os.environ.get("ZEROS")
  return {t for t in z.split(",") if t} if z is not None else default


def domains() -> dict[str, str]:
  out, tid = {}, None
  for line in open(DEV_SET, encoding="utf-8"):
    s = line.strip()
    if s.startswith("- id:"):
      tid = s.split(":", 1)[1].strip()
    elif s.startswith("domain:") and tid:
      out[tid] = s.split(":", 1)[1].strip().split()[0]
  return out


def manifest_jobs() -> dict[str, tuple[str, float]]:
  """Task id -> (trial directory, reward) for the trials in MANIFEST that got model responses
  (trials without any, e.g. after provider rate limits, have nothing to chart)."""
  out = {}
  for task, c in json.load(open(MANIFEST, encoding="utf-8"))["tasks"].items():
    hits = sorted(glob.glob(os.path.join(RUNS, c["run"], "attempt*/jobs/dev", c["trial"], "")))
    if not hits:
      continue
    t = json.load(open(os.path.join(hits[0], "agent/trajectory.json"), encoding="utf-8"))
    if t.get("final_metrics", {}).get("total_prompt_tokens", 0) > 0:
      out[task] = (hits[0], float(c["reward"]))
  return out
