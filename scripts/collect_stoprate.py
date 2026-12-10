"""Collects the plain-opencode stop-rate rerun (2026-12-10) into runs/plain_stoprate/.

The rerun repeats plain opencode (TimoKropp/ple-opencode-plain, same harness and model as its first
dev run) on 8 dev tasks: the 4 where its first run ended without a final answer, and 4 drawn at
random (random.Random(20261210).sample) from the other tasks it answered, without the Nextcloud task
whose image did not build then. Run with --no-export: nothing went into any entry's artifacts/.

Per valid trial it copies result.json, the agent log, trajectory and egress log, the verifier output
and the deliverables, and writes summary.csv (rerun next to the first plain run and the submission).
Trials that never reached the model are listed with the reason and not counted.

Usage: python scripts/collect_stoprate.py
"""
import csv
import glob
import json
import os
import re
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUNS = os.path.expanduser("~/ple/runs")
OUT = os.path.join(ROOT, "runs/plain_stoprate")
RUN_DIRS = ["opencode-plain-20261210-080005", "opencode-plain-20261210-080044", "opencode-plain-20261210-092829",
            "opencode-plain-20261210-102204", "opencode-plain-20261210-102234"]
STOPPED_FIRST = ["data-hall-mep-routing-offset", "division-26-specifications", "fire-test-validation-memo", "lv-cable-sizing"]
RANDOM = ["roof-deck-design", "footing-settlement-verification", "mv-conveyance-study", "shoring-design-verification"]
PLAIN_MANIFEST = os.path.expanduser("~/ple-opencode-plain/artifacts/manifest.json")
SUB_MANIFEST = os.path.join(ROOT, "harnesses/opencode/artifacts/manifest.json")
BUDGET_RE = re.compile(r"budget: (\{.*\})")


def trial_info(job: str) -> dict:
  d = json.load(open(os.path.join(job, "result.json")))
  log = next(iter(glob.glob(os.path.join(job, "agent/*.txt"))), None)
  text = open(log, errors="replace").read() if log else ""
  b = BUDGET_RE.findall(text)
  b = json.loads(b[-1]) if b else {}
  res = [l for l in text.splitlines() if l.startswith('{"type": "result"')]
  reward = ((d.get("verifier_result") or {}).get("rewards") or {}).get("reward")
  if "Spend cap breached" in text:
    invalid = ("Vertex AI spend cap (403) cut the run off at %.0f min after %d tool calls; the stop is not the agent's"
               % (b.get("elapsed_sec", 0) / 60, b.get("tool_calls", 0)) if b.get("tool_calls")
               else "Vertex AI spend cap (403): no model response")
  elif d.get("exception_info"):
    invalid = f"cancelled before the agent started ({d['exception_info'].get('exception_type')})"
  elif b.get("tool_calls", 0) == 0 and b.get("usd", 0) == 0:
    invalid = "no model response"
  else:
    invalid = ""
  return {"reward": reward, "final_answer": bool(res) and "without a final answer" not in res[-1],
          "usd": round(b.get("usd", 0.0), 2), "minutes": round(b.get("elapsed_sec", 0.0) / 60, 1),
          "tool_calls": b.get("tool_calls", 0), "rate_limit_errors": text.count("RateLimit"), "invalid": invalid}


def first_run(manifest: str, task: str) -> dict:
  c = json.load(open(manifest))["tasks"].get(task)
  if not c:
    return {}
  job = sorted(glob.glob(os.path.join(RUNS, c["run"], "attempt*/jobs/dev", c["trial"], "")))[0]
  return {"reward": c["reward"], **{k: v for k, v in trial_info(job).items() if k in ("final_answer",)}}


def main() -> None:
  if os.path.exists(OUT):
    shutil.rmtree(OUT)
  os.makedirs(OUT)
  rows, invalid = [], []
  for run in RUN_DIRS:
    for job in sorted(glob.glob(os.path.join(RUNS, run, "attempt*/jobs/dev/*/"))):
      if not os.path.exists(os.path.join(job, "result.json")):
        continue
      trial = os.path.basename(job.rstrip("/"))
      task = next(t for t in STOPPED_FIRST + RANDOM if trial.startswith(t[:32]))
      info = trial_info(job)
      if info["invalid"]:
        invalid.append((task, run, trial, info["invalid"]))
        continue
      dst = os.path.join(OUT, task)
      os.makedirs(os.path.join(dst, "agent"))
      shutil.copy(os.path.join(job, "result.json"), dst)
      for f in glob.glob(os.path.join(job, "agent/*")):
        if os.path.isfile(f) and os.path.basename(f) in ("trajectory.json", "opencode-plain.txt", "egress.log"):
          shutil.copy(f, os.path.join(dst, "agent"))
      for sub in ("deliverables", "verifier"):
        if os.path.isdir(os.path.join(job, sub)):
          shutil.copytree(os.path.join(job, sub), os.path.join(dst, sub))
      p1, s1 = first_run(PLAIN_MANIFEST, task), first_run(SUB_MANIFEST, task)
      rows.append({"task": task, "picked_because": "stopped in first run" if task in STOPPED_FIRST else "random draw",
                   "run": run, "trial": trial, "final_answer": info["final_answer"],
                   "score": info["reward"], "usd": info["usd"], "minutes": info["minutes"],
                   "tool_calls": info["tool_calls"], "rate_limit_errors": info["rate_limit_errors"],
                   "first_run_final_answer": p1.get("final_answer"), "first_run_score": p1.get("reward"),
                   "submission_final_answer": s1.get("final_answer"), "submission_score": s1.get("reward")})
  rows.sort(key=lambda r: (r["picked_because"] != "stopped in first run", r["task"]))
  with open(os.path.join(OUT, "summary.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
    w.writeheader()
    w.writerows(rows)
  with open(os.path.join(OUT, "invalid_trials.csv"), "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["task", "run", "trial", "why it does not count"])
    w.writerows(invalid)
  for r in rows:
    print(f"{r['task']:34s} {r['picked_because']:22s} answer={r['final_answer']!s:5s} score={r['score']:.2f} "
          f"first={r['first_run_score']} sub={r['submission_score']}")
  print("invalid:", [(t, why) for t, _, _, why in invalid])


if __name__ == "__main__":
  main()
