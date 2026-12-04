#!/usr/bin/env python3
"""Experiment runner for git-loop: a matrix of configs x models x tasks x seeds.

Usage (from the repository root):
  python harnesses/git_loop/experiments/run_matrix.py MATRIX.json \
      --env-file ~/ple/local.env [--ple ~/ple] [--out /srv/ple-runs/experiments] \
      [--dry-run] [--record] [--allow-dirty]

MATRIX.json:
  {"name": "smoke",
   "tasks": ["<dev task id>"],
   "models": ["gemini-3.8-flash"],
   "configs": {"default": {}, "all_off": {"preset": "all_off"}},
   "seeds": [1]}

Per cell the runner
  1. builds an entry outside the repository: a detached worktree of the
     committed HEAD plus a submission.yaml that serves
     harnesses/git_loop/serve.py with model_api google-cloud/<model> and the
     cell's config in env GITLOOP_CONFIG (one entry per commit/config/model),
  2. runs `eval/run.py <entry> --tasks <task> --no-export --out <cell>/run`,
  3. extracts the GITLOOP metric lines into <cell>/metrics.jsonl and the
     workspace bundle into <artifacts>/<name>/<cell>.bundle,
  4. writes <cell>/cell.json; with --record also a row in runs/ (record_run.py).
Resume: a cell with cell.json status "done" is skipped; a half-finished run
folder is moved aside and the cell runs again.
"""

import argparse
import base64
import hashlib
import json
import pathlib
import shutil
import subprocess
import sys
import time

HERE = pathlib.Path(__file__).resolve()
REPO = HERE.parents[3]
sys.path.insert(0, str(REPO))

from harnesses.git_loop import config as config_mod  # noqa: E402
from harnesses.git_loop.metrics import BUNDLE_PREFIX, PREFIX  # noqa: E402

TRACKED_FOR_HARNESS = ("harnesses", "taskbridge.py", "requirements.txt")


def git(*args, cwd=REPO):
  return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                        text=True).stdout.strip()


def submission_yaml(model, cfg_json):
  quoted = cfg_json.replace("'", "''")
  return ("name: git-loop\n"
          f"model_api: google-cloud/{model}\n"
          "install: >-\n"
          "  uv venv --python 3.12 /opt/harness/venv\n"
          "  && uv pip install --python /opt/harness/venv/bin/python -r {src}/harnesses/git_loop/requirements.txt\n"
          "serve: /opt/harness/venv/bin/python {src}/harnesses/git_loop/serve.py\n"
          "env:\n"
          f"  GITLOOP_CONFIG: '{quoted}'\n")


def make_entry(exp_dir, commit, cfg_hash, model, cfg_json):
  path = exp_dir / "entries" / f"{commit[:7]}-{cfg_hash}-{model}"
  if not path.exists():
    path.parent.mkdir(parents=True, exist_ok=True)
    git("worktree", "add", "--detach", str(path), commit)
    (path / "submission.yaml").write_text(submission_yaml(model, cfg_json))
  return path


def extract(run_dir, cell_dir, bundle_dest):
  """GITLOOP lines -> metrics.jsonl; GITLOOP_BUNDLE chunks -> bundle file."""
  lines, chunks = [], {}
  for log in sorted(run_dir.glob("**/agent/serve.log")):
    for line in log.read_text(errors="replace").splitlines():
      if line.startswith(PREFIX):
        lines.append(line[len(PREFIX):])
      elif line.startswith(BUNDLE_PREFIX):
        head, _, data = line[len(BUNDLE_PREFIX):].partition(" ")
        i, n = map(int, head.split("/"))
        chunks.setdefault(n, {})[i] = data
  (cell_dir / "metrics.jsonl").write_text("\n".join(lines) + ("\n" if lines else ""))
  events = [json.loads(l) for l in lines]
  info = next((e for e in reversed(events) if e.get("event") == "bundle"), None)
  bundle = None
  for n, parts in chunks.items():
    if len(parts) == n:
      data = base64.b64decode("".join(parts[i] for i in range(1, n + 1)))
      if info and hashlib.sha256(data).hexdigest() != info.get("sha256"):
        continue
      bundle_dest.parent.mkdir(parents=True, exist_ok=True)
      bundle_dest.write_bytes(data)
      bundle = str(bundle_dest)
  end = next((e for e in reversed(events) if e.get("event") == "run_end"), {})
  return {"events": len(events), "bundle": bundle, "cost_total_usd": end.get("cost_total_usd", "n/a"),
          "final_key": end.get("key"), "error": end.get("error")}


def cells(matrix):
  for label, over in matrix["configs"].items():
    for model in matrix["models"]:
      for task in matrix["tasks"]:
        for seed in matrix.get("seeds", [1]):
          yield label, over, model, task, seed


def main():
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  ap.add_argument("matrix", type=pathlib.Path)
  ap.add_argument("--ple", type=pathlib.Path, default=pathlib.Path("~/ple"))
  ap.add_argument("--env-file", type=pathlib.Path)
  ap.add_argument("--out", type=pathlib.Path, default=pathlib.Path("/srv/ple-runs/experiments"))
  ap.add_argument("--artifacts", type=pathlib.Path, default=pathlib.Path("/srv/ple-artifacts"))
  ap.add_argument("--dry-run", action="store_true")
  ap.add_argument("--record", action="store_true", help="add each finished cell to runs/")
  ap.add_argument("--allow-dirty", action="store_true")
  args = ap.parse_args()

  matrix = json.loads(args.matrix.read_text())
  ple = args.ple.expanduser()
  out = args.out.expanduser().resolve()
  if REPO in (out, *out.parents):
    sys.exit(f"--out {out} lies inside the repository; refused")
  dirty = git("status", "--porcelain", "--", *TRACKED_FOR_HARNESS)
  if dirty and not args.allow_dirty:
    sys.exit(f"uncommitted harness changes (commit first or --allow-dirty):\n{dirty}")
  commit = git("rev-parse", "HEAD")
  exp_dir = out / matrix["name"]
  exp_dir.mkdir(parents=True, exist_ok=True)
  (exp_dir / "matrix.json").write_text(json.dumps(matrix, indent=1))

  for label, over, model, task, seed in cells(matrix):
    cfg = config_mod.load({"GITLOOP_CONFIG": json.dumps(over)})
    cfg_hash = config_mod.config_hash(cfg)
    cell_id = f"{label}__{model}__{task}__s{seed}"
    cell_dir = exp_dir / "cells" / cell_id
    state = cell_dir / "cell.json"
    if state.is_file() and json.loads(state.read_text()).get("status") == "done":
      print(f"skip {cell_id} (done)")
      continue
    cell_dir.mkdir(parents=True, exist_ok=True)
    run_dir = cell_dir / "run"
    if run_dir.exists():
      run_dir.rename(cell_dir / f"run.failed-{time.strftime('%Y%m%d-%H%M%S')}")
    rec = {"cell_id": cell_id, "experiment": matrix["name"], "config_label": label,
           "config_overrides": over, "config": cfg, "config_hash": cfg_hash, "model": model,
           "task": task, "seed": seed, "commit": commit, "run_dir": str(run_dir),
           "status": "running", "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    cfg_json = json.dumps(over, separators=(",", ":"))
    if args.dry_run:
      print(f"would run {cell_id} (config {cfg_hash}, commit {commit[:7]})")
      continue
    entry = make_entry(exp_dir, commit, cfg_hash, model, cfg_json)
    rec["entry"] = str(entry)
    state.write_text(json.dumps(rec, indent=1))
    cmd = ["uv", "run", "python", "eval/run.py", str(entry), "--tasks", task,
           "--no-export", "--out", str(run_dir)]
    if args.env_file:
      cmd += ["--env-file", str(args.env_file.expanduser())]
    print(f"run {cell_id}: {' '.join(cmd[:5])} ...", flush=True)
    with (cell_dir / "eval.log").open("w") as log:
      rc = subprocess.run(cmd, cwd=ple, stdout=log, stderr=subprocess.STDOUT).returncode
    res = json.loads((run_dir / "results.json").read_text()) if (run_dir / "results.json").is_file() else {}
    rec.update(extract(run_dir, cell_dir, args.artifacts / matrix["name"] / f"{cell_id}.bundle"))
    # an interrupted or unmeasured run is "failed": not skipped on resume, not recorded
    measured = bool(res) and res.get("complete") is not False and not res.get("unmeasured")
    rec.update(returncode=rc, score=res.get("score", "n/a") if measured else "n/a",
               status="done" if measured else "failed", finished=time.strftime("%Y-%m-%dT%H:%M:%S"))
    state.write_text(json.dumps(rec, indent=1, default=str))
    print(f"{cell_id}: score {rec['score']}, list-price cost {rec['cost_total_usd']}", flush=True)
    if args.record and measured:
      cost = rec["cost_total_usd"]
      note = (f"git-loop {label} (config {cfg_hash}), experiment {matrix['name']}. "
              + (f"Listenpreis-Kosten ${cost:.2f} aus Tokens berechnet, daher nicht in cost_usd."
                 if isinstance(cost, (int, float)) else ""))
      subprocess.run([sys.executable, str(REPO / "scripts" / "record_run.py"), str(run_dir),
                      "--run-id", f"{time.strftime('%Y-%m-%d')}_git-loop_{label}_{cfg_hash[:6]}_s{seed}",
                      "--approach", "git-loop", "--config-hash", cfg_hash, "--commit", commit,
                      "--harness-base", "git-loop", "--note", note], check=False)


if __name__ == "__main__":
  main()
