"""Cross-model table for the write-up: score per harness, paired delta, tokens and cost per task.

Scores and costs come from the per-run CSVs (runs/compare_plain.csv for Hydrogen, runs/gemma/gemma_runs.csv,
runs/gptoss/gptoss_runs.csv); tokens from each task's trajectory.json (final_metrics). Hydrogen uses the 27
paired tasks, Gemma and gpt-oss the 24 paired tasks that still build. Writes runs/cross_model.csv.
"""
import csv, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
H = os.path.expanduser("~")
MODELS = [
  ("google-cloud/gemini-4-hydrogen", "runs/compare_plain.csv", "submission", "plain opencode", "cost_usd",
   os.path.join(ROOT, "harnesses/opencode/artifacts"), f"{H}/ple-opencode-plain/artifacts"),
  ("google-cloud/gemma-4-26b", "runs/gemma/gemma_runs.csv", "our harness", "baseline wrapper", "usd",
   f"{H}/ple/runs/opencode-gemma-20261210-151859/artifacts", f"{H}/ple/runs/opencode-plain-gemma-20261210-151902/artifacts"),
  ("google-cloud/gpt-oss-120b", "runs/gptoss/gptoss_runs.csv", "our harness", "baseline wrapper", "usd",
   f"{H}/ple/runs/opencode-gptoss-20261210-131304/artifacts", f"{H}/ple/runs/opencode-plain-gptoss-20261210-131307/artifacts"),
]


def tokens(folder, task):
  try:
    m = json.load(open(os.path.join(folder, task, "trajectory.json"))).get("final_metrics") or {}
  except FileNotFoundError:
    return (0, 0, 0)
  return (m.get("total_prompt_tokens") or 0, m.get("total_completion_tokens") or 0, m.get("total_cached_tokens") or 0)


out = []
for api, path, ours, base, cost_col, ours_dir, base_dir in MODELS:
  rows = list(csv.DictReader(open(os.path.join(ROOT, path))))
  by = {(r["harness"], r["task"]): r for r in rows}
  tasks = sorted({t for h, t in by if (ours, t) in by and (base, t) in by})
  n = len(tasks)
  s_o = sum(float(by[(ours, t)]["score"]) for t in tasks) / n
  s_b = sum(float(by[(base, t)]["score"]) for t in tasks) / n
  usd = sum(float(by[(ours, t)][cost_col]) for t in tasks) / n
  tok = [tokens(ours_dir, t) for t in tasks]
  tin, tout, tcache = (sum(x[i] for x in tok) / n for i in range(3))
  out.append(dict(model_api=api, tasks=n, baseline=round(s_b, 3), ours=round(s_o, 3), delta=round(s_o - s_b, 3),
                  tokens_in_m=round(tin / 1e6, 2), tokens_out_k=round(tout / 1e3, 1), cached_m=round(tcache / 1e6, 2),
                  usd_per_task=round(usd, 2)))

with open(os.path.join(ROOT, "runs/cross_model.csv"), "w", newline="") as fh:
  w = csv.DictWriter(fh, fieldnames=list(out[0]))
  w.writeheader(); w.writerows(out)
for r in out:
  print(r)
