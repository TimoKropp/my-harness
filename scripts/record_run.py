#!/usr/bin/env python3
"""Records an eval/run.py run in this repository's run history.

Reads the run folder that eval/run.py wrote (results.json, export.json,
attempt*/ and tasks/), copies its results into runs/<run-id>/, writes
runs/<run-id>/meta.json, and rebuilds runs/runs.csv and runs/RUNS.md.

Usage:
  python scripts/record_run.py ~/ple/runs/<name>-<YYYYMMDD-HHMMSS> \
      [--label baseline] [--note "..."] [--cost-usd 3.04] [--run-id ID]

Sources of each value (nothing is estimated; a value no source records is
written as "n/a"):
  - model, date, scores, runtime, tokens, tasks revision: results.json
  - harness base and commit: export.json (falls back to artifacts/manifest.json),
    harness base is `name` from submission.yaml at that commit
  - attempts: number of attempt<N>/ folders in the run
  - time budget: [agent] timeout_sec in the run's tasks/<id>/task.toml
  - reasoning effort, max output tokens, max turns: the environment variables
    REASONING_EFFORT, MAX_OUTPUT_TOKENS and MAX_TURNS when this script runs
    (set them the same way you set them for the run; unset means "n/a", i.e.
    the harness default applied)
  - cost: only what you pass with --cost-usd (eval/run.py records no cost)

Traces: TRACE lines of each trial's agent/serve.log go to
runs/<run-id>/traces/<task>.jsonl; scripts/failure_report.py then writes
runs/<run-id>/failures.md. RUNS.md and runs.csv get score and most frequent
failure category per domain (older runs are evaluated in memory, not changed).

Run artifacts are copied to runs/<run-id>/artifacts/, a path the kit leaves
out of the harness bundle. The entry's top-level artifacts/ (the submission)
is not touched.
"""

import argparse
import csv
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tomllib

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import failure_report  # noqa: E402

NA = "n/a"
REPO = pathlib.Path(__file__).resolve().parent.parent
RUNS = REPO / "runs"
CSV_PATH = RUNS / "runs.csv"
MD_PATH = RUNS / "RUNS.md"
ENV_PARAMS = {
    "reasoning_effort": "REASONING_EFFORT",
    "max_output_tokens": "MAX_OUTPUT_TOKENS",
    "max_turns": "MAX_TURNS",
}
BASE_COLUMNS = [
    "run_id", "date", "harness_base", "harness_commit", "model",
    "reasoning_effort", "max_output_tokens", "max_turns", "time_budget_sec",
    "attempts", "n_tasks", "n_measured", "mean_score", "runtime_sec",
    "tokens_input", "tokens_cache", "tokens_output", "cost_usd", "source_run",
    "note",
]
SCORE_PREFIX = "score:"
DOMAIN_SCORE = "score_domain:"
TOP_FAILURE = "top_failure:"
DOMAIN_COLUMNS = ([DOMAIN_SCORE + d for d in failure_report.DOMAINS]
                  + [TOP_FAILURE + d for d in failure_report.DOMAINS])


def load_json(path: pathlib.Path):
  return json.loads(path.read_text()) if path.is_file() else None


def git(*args: str) -> str | None:
  try:
    return subprocess.run(
        ["git", "-C", str(REPO), *args], check=True, capture_output=True,
        text=True,
    ).stdout
  except subprocess.CalledProcessError:
    return None


def harness_info(run: pathlib.Path) -> dict:
  """Harness name, commit and dirty flag as eval/run.py recorded them."""
  for rec in (load_json(run / "export.json"),
              load_json(run / "artifacts" / "manifest.json")):
    if rec and rec.get("harness"):
      h = rec["harness"]
      return {"name": h.get("name"), "commit": h.get("commit"),
              "dirty": h.get("dirty"), "tree": h.get("tree")}
  return {}


def harness_base(commit: str | None, fallback: str | None) -> str:
  """`name` from submission.yaml at the harness commit."""
  text = git("show", f"{commit}:submission.yaml") if commit else None
  if text:
    m = re.search(r"^name:\s*(\S+)", text, re.MULTILINE)
    if m:
      return m.group(1)
  return fallback or NA


def time_budget(run: pathlib.Path, task_ids: list[str]) -> str:
  """[agent] timeout_sec from the run's task.toml files ("a/b" if they differ)."""
  values = []
  for t in task_ids:
    p = run / "tasks" / t / "task.toml"
    if p.is_file():
      v = tomllib.loads(p.read_text()).get("agent", {}).get("timeout_sec")
      if v is not None:
        values.append(int(float(v)))
  uniq = sorted(set(values))
  if not uniq or len(values) != len(task_ids):
    return NA if not uniq else "/".join(map(str, uniq)) + " (partial)"
  return "/".join(map(str, uniq))


def attempts(run: pathlib.Path) -> str:
  n = sum(1 for p in run.iterdir() if p.is_dir() and re.fullmatch(r"attempt\d+", p.name))
  return str(n) if n else NA


def dev_set_size() -> int | None:
  """Number of dev tasks in the kit's eval/dev_set.yaml (PLE_DIR, default ~/ple)."""
  p = pathlib.Path(os.environ.get("PLE_DIR", "~/ple")).expanduser() / "eval" / "dev_set.yaml"
  if not p.is_file():
    return None
  return len(re.findall(r"^- id:", p.read_text(), re.MULTILINE)) or None


def fmt(v) -> str:
  if v is None or v == "":
    return NA
  if isinstance(v, float):
    return f"{v:.6g}"
  return str(v)


def build_meta(run: pathlib.Path, run_id: str, args) -> dict:
  res = load_json(run / "results.json")
  if not res:
    sys.exit(f"no results.json in {run}")
  tasks = res.get("tasks", [])
  ids = [t["id"] for t in tasks]
  h = harness_info(run)
  tok = {k: None for k in ("input", "cache", "output")}
  for t in tasks:
    for k in tok:
      v = (t.get("tokens") or {}).get(k)
      if v is not None:
        tok[k] = (tok[k] or 0) + v
  secs = [t.get("seconds") for t in tasks]
  size = dev_set_size()
  return {
      "run_id": run_id,
      "date": res.get("date") or NA,
      "source_run": run.name,
      "harness_base": harness_base(h.get("commit"), h.get("name") or res.get("submission")),
      "harness_commit": h.get("commit") or NA,
      "harness_dirty": h.get("dirty") if h else NA,
      "harness_tree": h.get("tree") or NA,
      "model": res.get("model") or NA,
      "params": {
          **{k: os.environ.get(env) or NA for k, env in ENV_PARAMS.items()},
          "time_budget_sec": time_budget(run, ids),
          "attempts": attempts(run),
      },
      "tasks_repo": res.get("tasks_repo") or NA,
      "tasks_revision": res.get("tasks_revision") or NA,
      "dev_set_size": size if size else NA,
      "tasks": ids,
      "scores": {t["id"]: t.get("score") for t in tasks},
      "per_task": {
          t["id"]: {
              "score": t.get("score"), "reward": t.get("reward"),
              "measured": t.get("measured"), "status": t.get("status"),
              "seconds": t.get("seconds"), "tokens": t.get("tokens"),
              "trial": t.get("trial"),
          } for t in tasks
      },
      "mean_score": res.get("score"),
      "complete": res.get("complete"),
      "unmeasured": res.get("unmeasured", []),
      "runtime_sec": sum(secs) if secs and None not in secs else NA,
      "tokens": {k: (v if v is not None else NA) for k, v in tok.items()},
      "cost_usd": args.cost_usd if args.cost_usd is not None else NA,
      "note": args.note or "",
  }


def copy_run(run: pathlib.Path, dest: pathlib.Path) -> None:
  dest.mkdir(parents=True, exist_ok=True)
  for name in ("results.json", "export.json"):
    if (run / name).is_file():
      shutil.copy2(run / name, dest / name)
  if (run / "artifacts").is_dir():
    shutil.rmtree(dest / "artifacts", ignore_errors=True)
    shutil.copytree(run / "artifacts", dest / "artifacts")
  extract_traces(run, dest)


def extract_traces(run: pathlib.Path, dest: pathlib.Path) -> int:
  """TRACE lines of each measured trial's agent/serve.log -> traces/<task>.jsonl."""
  res = load_json(run / "results.json") or {}
  n = 0
  out_dir = dest / "traces"
  for t in res.get("tasks", []):
    log = run / (t.get("trial") or "") / "agent" / "serve.log"
    if not t.get("trial") or not log.is_file():
      continue
    lines = [l[6:] for l in log.read_text(errors="replace").splitlines() if l.startswith("TRACE ")]
    if lines:
      out_dir.mkdir(parents=True, exist_ok=True)
      (out_dir / f"{t['id']}.jsonl").write_text("\n".join(lines) + "\n")
      n += len(lines)
  return n


def domain_columns(run_id: str) -> dict:
  """Score and most frequent failure per domain from runs/<id>/failures.json."""
  d = RUNS / run_id
  rep = load_json(d / "failures.json")
  if rep is None and (d / "results.json").is_file():
    rep = failure_report.build(d)  # in memory only: older run folders stay untouched
  out = {}
  for dom in failure_report.DOMAINS:
    out[DOMAIN_SCORE + dom] = fmt((rep or {}).get("domain_scores", {}).get(dom, NA))
    out[TOP_FAILURE + dom] = fmt((rep or {}).get("top_failure", {}).get(dom, NA))
  return out


def csv_row(meta: dict) -> dict:
  p = meta["params"]
  row = {
      "run_id": meta["run_id"], "date": meta["date"],
      "harness_base": meta["harness_base"], "harness_commit": meta["harness_commit"],
      "model": meta["model"], "reasoning_effort": p["reasoning_effort"],
      "max_output_tokens": p["max_output_tokens"], "max_turns": p["max_turns"],
      "time_budget_sec": p["time_budget_sec"], "attempts": p["attempts"],
      "n_tasks": len(meta["tasks"]),
      "n_measured": sum(1 for t in meta["per_task"].values() if t["measured"]),
      "mean_score": meta["mean_score"], "runtime_sec": meta["runtime_sec"],
      "tokens_input": meta["tokens"]["input"], "tokens_cache": meta["tokens"]["cache"],
      "tokens_output": meta["tokens"]["output"], "cost_usd": meta["cost_usd"],
      "source_run": meta["source_run"], "note": meta["note"],
  }
  for t, s in meta["scores"].items():
    row[SCORE_PREFIX + t] = s
  return {k: fmt(v) for k, v in row.items()}


def write_csv(rows: list[dict]) -> list[str]:
  tasks = sorted({k for r in rows for k in r if k.startswith(SCORE_PREFIX)})
  cols = BASE_COLUMNS + DOMAIN_COLUMNS + tasks
  rows.sort(key=lambda r: (r["date"], r["run_id"]), reverse=True)
  with CSV_PATH.open("w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, restval="", extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
  return cols


def write_md(rows: list[dict]) -> None:
  head = (
      "# Run-Übersicht\n\n"
      "Eine Zeile pro Lauf, neueste oben. Erzeugt von `scripts/record_run.py` "
      "aus `runs/runs.csv` – nicht von Hand bearbeiten.\n\n"
      "> **Vergleichbarkeit:** Läufe sind nur auf gemeinsamen Tasks vergleichbar. "
      "Der Mean Score ist der Mittelwert über die Tasks *des jeweiligen Laufs*; "
      "vergleiche bei unterschiedlicher Task-Auswahl die Scores pro Task "
      "(`runs.csv` bzw. `meta.json`).\n\n"
      "Score pro Fachgebiet: Mittel der Tasks dieses Fachgebiets (Task-Domain aus "
      "eval/dev_set.yaml), S/C/E/M = structural/civil/electrical/mechanical. Häufigster "
      "Fehler: nach Fachgebiet des Experiments aus den Traces (`failures.md` des Laufs); "
      "Läufe ohne Traces (minimal, plan-verify) haben dort `n/a`.\n\n"
      "`n/a` = von keiner Quelle erfasst (nicht geschätzt). Bei Reasoning-Effort, "
      "Max-Output-Tokens und Max-Turns heißt `n/a`: beim Eintragen war die "
      "Umgebungsvariable nicht gesetzt (eval/run.py speichert diese Werte nicht; "
      "ohne Variable gilt der Default in `serve.py`).\n\n"
  )
  cols = ["Run-ID", "Datum", "Harness-Basis", "Harness-Commit", "Modell",
          "Parameter", "Tasks", "Mean Score", "Score pro Task", "Score pro Fachgebiet",
          "Häufigster Fehler pro Fachgebiet", "Laufzeit", "Kosten", "Notiz"]
  lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
  for r in rows:
    params = (f"effort={r['reasoning_effort']}, max_out={r['max_output_tokens']}, "
              f"max_turns={r['max_turns']}, budget={r['time_budget_sec']} s, "
              f"attempts={r['attempts']}")
    commit = r["harness_commit"][:7] if r["harness_commit"] != NA else NA
    runtime = r["runtime_sec"] + " s" if r["runtime_sec"] != NA else NA
    cost = "$" + r["cost_usd"] if r["cost_usd"] != NA else NA
    tasks = f"{r['n_tasks']} ({r['n_measured']} gemessen)"
    doms = failure_report.DOMAINS
    dscore = " / ".join(f"{d[0].upper()} {r.get(DOMAIN_SCORE + d, NA)}" for d in doms)
    tops = [f"{d[0].upper()} {r.get(TOP_FAILURE + d, NA)}" for d in doms
            if r.get(TOP_FAILURE + d, NA) != NA]
    has_fail = (RUNS / r["run_id"] / "failures.md").is_file()
    dfail = ("; ".join(tops) or NA) + (f" ([failures.md]({r['run_id']}/failures.md))" if has_fail else "")
    cells = [r["run_id"], r["date"][:10], r["harness_base"], f"`{commit}`",
             r["model"], params, tasks, r["mean_score"],
             f"[meta.json]({r['run_id']}/meta.json)", dscore, dfail, runtime, cost,
             r["note"].replace("|", "\\|")]
    lines.append("| " + " | ".join(cells) + " |")
  MD_PATH.write_text(head + "\n".join(lines) + "\n")


def main() -> None:
  ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
  ap.add_argument("run", type=pathlib.Path, help="eval/run.py output folder")
  ap.add_argument("--run-id", help="default: <YYYY-MM-DD>_<harness>[_<label>]")
  ap.add_argument("--label", help="suffix for the default run id, e.g. baseline")
  ap.add_argument("--note", default="", help="free-text note")
  ap.add_argument("--cost-usd", type=float, help="cost from your billing (else n/a)")
  ap.add_argument("--force", action="store_true",
                  help="replace an existing run id recorded from a different source run")
  args = ap.parse_args()

  run = args.run.expanduser().resolve()
  if not (run / "results.json").is_file():
    sys.exit(f"{run} is not an eval/run.py run folder (no results.json)")
  provisional = build_meta(run, "", args)
  run_id = args.run_id or "_".join(
      x for x in (provisional["date"][:10], provisional["harness_base"], args.label) if x)
  meta = build_meta(run, run_id, args)
  size = meta["dev_set_size"]
  if size != NA and len(meta["tasks"]) < size:
    cover = f"Teilmenge: {len(meta['tasks'])}/{size} Dev-Tasks ({', '.join(meta['tasks'])})"
    meta["note"] = f"{cover}. {meta['note']}".strip() if meta["note"] else cover

  dest = RUNS / run_id
  old = load_json(dest / "meta.json")
  if old and old.get("source_run") != meta["source_run"] and not args.force:
    sys.exit(f"{run_id} already holds {old.get('source_run')}; pass --label or --run-id "
             "for a new id, or --force to replace it")
  copy_run(run, dest)
  rep = failure_report.write(dest)
  meta["domain_scores"] = rep["domain_scores"]
  meta["top_failure"] = rep["top_failure"]
  meta["unit_checker_cost_share"] = rep["unit_checker_share"]
  (dest / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n")

  rows = []
  if CSV_PATH.is_file():
    with CSV_PATH.open(newline="") as f:
      rows = [r for r in csv.DictReader(f) if r["run_id"] != run_id]
  rows.append(csv_row(meta))
  for r in rows:  # (re)compute the per-domain columns for every run
    r.update(domain_columns(r["run_id"]))
  write_csv(rows)
  write_md(rows)
  print(f"recorded {run_id}: mean {fmt(meta['mean_score'])} over {len(meta['tasks'])} task(s) -> {dest}")


if __name__ == "__main__":
  main()
