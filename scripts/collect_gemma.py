"""Collect the Gemma 4 26B runs of both harnesses (not part of the entry) into runs/gemma/gemma_runs.csv."""
import csv, glob, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from collect_stoprate import RUNS, trial_info, BUDGET_RE

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RUN_DIRS = {"our harness": "opencode-gemma-20261210-151859", "baseline wrapper": "opencode-plain-gemma-20261210-151902"}
CONT_RE = re.compile(r'continue_rounds"?: *(\d+)')


def ending(text: str, final: str, job: str) -> str:
  if "Expected a maximum of 4 images" in text:
    return "endpoint rejected request (5th image, HTTP 400)"
  if "Grayscale images are not supported" in text:
    return "endpoint rejected request (grayscale image, HTTP 400)"
  if "without a final answer" in final:
    return "silent exit (no final answer)"
  body = final.split('"result": "', 1)[-1]
  if body.startswith("## Objective") or body.startswith("## Goal"):
    return "context summary taken as answer"
  return "final message"


def main() -> None:
  rows = []
  for harness, run in RUN_DIRS.items():
    for job in sorted(glob.glob(os.path.join(RUNS, run, "attempt*/jobs/dev/*/"))):
      if not os.path.exists(os.path.join(job, "result.json")):
        continue
      task = re.sub(r"__.*", "", os.path.basename(job.rstrip("/")))
      log = next(iter(glob.glob(os.path.join(job, "agent/*.txt"))), None)
      text = open(log, errors="replace").read() if log else ""
      res = [l for l in text.splitlines() if l.startswith('{"type": "result"')]
      final = res[-1] if res else ""
      info = trial_info(job)
      c = CONT_RE.findall(text)
      files = [f for f in glob.glob(os.path.join(job, "deliverables/**"), recursive=True)
               if os.path.isfile(f) and os.path.basename(f) not in ("capture.json", "final_message.md")]
      rows.append({"harness": harness, "task": task, "run": run, "score": round(info["reward"] or 0.0, 6),
                   "usd": info["usd"], "tool_calls": info["tool_calls"], "minutes": info["minutes"],
                   "continue_rounds": int(c[-1]) if c else "", "deliverable_files": len(files),
                   "end": ending(text, final, job), "invalid": info["invalid"], "final": final[:160]})
  out = os.path.join(ROOT, "runs/gemma/gemma_runs.csv")
  with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
  print(out, len(rows))


if __name__ == "__main__":
  main()
