#!/usr/bin/env python3
"""Fehlerbericht eines Laufs aus seinen Traces.

Usage:
  python scripts/failure_report.py runs/<run-id>

Liest runs/<run-id>/traces/*.jsonl (von record_run.py aus den serve.log der
Trials extrahiert) und runs/<run-id>/results.json, schreibt
runs/<run-id>/failures.md und failures.json:
  (a) Fachgebiet x Fehlerkategorie (Anzahl), nach Fachgebiet des Experiments
      (vom LAB_PLANNER vergeben) und nach Fachgebiet des Tasks (dev_set.yaml)
  (b) Score pro Fachgebiet (Task-Domain aus ~/ple/eval/dev_set.yaml, PLE_DIR)
  (c) pro Fachgebiet die drei häufigsten Fehler mit je einem Beispiel
  (d) Experimente, die die Budget-Regel abgebrochen hätte, und ihr Ergebnis
  (e) Anteil der UNIT_CHECKER-Kosten an den Gesamtkosten
Fehlende Werte: n/a.
"""

import collections
import json
import os
import pathlib
import re
import sys

NA = "n/a"
DOMAINS = ("structural", "civil", "electrical", "mechanical")
CATEGORIES = (
    "source_not_found", "dimension_mismatch", "out_of_range", "independent_mismatch",
    "norm_edition_conflict", "unverified_input", "calc_error", "table_lookup_out_of_range",
    "lookup_rule_missing", "incompatible_aggregation", "schedule_cycle",
    "verifier_gap_missing_part", "verifier_gap_wrong_value", "verifier_gap_format", "timeout",
)
# warnings are counted separately: a range warning never blocks
WARN_EVENTS = {"check_warn"}


def task_domains():
  """{task id: domain key} from the kit's dev_set.yaml (reporting only)."""
  p = pathlib.Path(os.environ.get("PLE_DIR", "~/ple")).expanduser() / "eval" / "dev_set.yaml"
  if not p.is_file():
    return {}
  out, cur = {}, None
  for line in p.read_text().splitlines():
    m = re.match(r"- id: (\S+)", line)
    if m:
      cur = m.group(1)
    m = re.match(r"\s+domain: (\w+)", line)
    if m and cur:
      out[cur] = m.group(1).lower()
  return out


def load_traces(run_dir):
  events = []
  for p in sorted((run_dir / "traces").glob("*.jsonl")):
    for n, line in enumerate(p.read_text().splitlines(), 1):
      try:
        e = json.loads(line)
      except ValueError:
        continue
      e["_task"] = p.stem
      e["_ref"] = f"traces/{p.name}:{n}"
      events.append(e)
  return events


def short(e, n=200):
  d = {k: v for k, v in e.get("details", {}).items() if v not in (None, "", [], {})}
  s = json.dumps(d, ensure_ascii=False, default=str)
  return s if len(s) <= n else s[: n - 1] + "…"


def build(run_dir):
  run_dir = pathlib.Path(run_dir)
  results = json.loads((run_dir / "results.json").read_text()) if (run_dir / "results.json").is_file() else {}
  dom_of = task_domains()
  events = load_traces(run_dir)
  failures = [e for e in events if e.get("category") in CATEGORIES and e["event"] not in WARN_EVENTS]
  warnings = [e for e in events if e["event"] in WARN_EVENTS]
  by_exp_disc = collections.defaultdict(collections.Counter)
  by_task_dom = collections.defaultdict(collections.Counter)
  examples = {}
  for e in failures:
    d = e.get("discipline") or NA
    by_exp_disc[d][e["category"]] += 1
    by_task_dom[dom_of.get(e["_task"], NA)][e["category"]] += 1
    examples.setdefault((d, e["category"]), e)
  # (b) scores per task domain
  scores = collections.defaultdict(list)
  for t in results.get("tasks", []):
    scores[dom_of.get(t["id"], NA)].append(t.get("score"))
  domain_scores = {d: (sum(s for s in scores[d] if s is not None) / len(scores[d]) if scores.get(d) else NA)
                   for d in DOMAINS}
  domain_tasks = {d: len(scores.get(d, [])) for d in DOMAINS}
  # (c) top 3 per discipline
  top = {}
  for d, cnt in by_exp_disc.items():
    top[d] = [{"category": c, "count": n, "task": examples[(d, c)]["_task"],
               "experiment": examples[(d, c)].get("experiment", NA),
               "excerpt": short(examples[(d, c)]), "ref": examples[(d, c)]["_ref"]}
              for c, n in cnt.most_common(3)]
  # (d) would-abort experiments and their outcome
  ends = {(e["_task"], e.get("experiment")): e for e in events if e["event"] == "experiment_end"}
  task_score = {t["id"]: t.get("score") for t in results.get("tasks", [])}
  aborts = []
  for e in events:
    if e["event"] != "budget_would_abort" or str(e.get("experiment", "")).startswith("_"):
      continue
    end = ends.get((e["_task"], e.get("experiment")), {})
    aborts.append({"task": e["_task"], "experiment": e.get("experiment"),
                   "discipline": e.get("discipline"), "reason": e["details"].get("reason"),
                   "status": end.get("details", {}).get("status", NA),
                   "in_hypothesis": end.get("details", {}).get("in_hypothesis", NA),
                   "task_score": task_score.get(e["_task"], NA), "ref": e["_ref"]})
  n_experiments = sum(1 for e in events if e["event"] == "experiment_start")
  # (e) unit checker share from per-call costs
  cost_role = collections.Counter()
  cost_known = False
  for e in events:
    if e["event"] == "model_call" and e["details"].get("cost_usd") is not None:
      cost_known = True
      cost_role[e.get("role") or NA] += e["details"]["cost_usd"]
  total = sum(cost_role.values())
  uc_share = (cost_role["unit_checker"] / total) if cost_known and total else NA
  top_failure = {d: (top[d][0]["category"] if top.get(d) else NA) for d in DOMAINS}
  return {
      "run": run_dir.name, "has_traces": bool(events), "n_events": len(events),
      "n_experiments": n_experiments,
      "failures_by_experiment_discipline": {d: dict(c) for d, c in by_exp_disc.items()},
      "failures_by_task_domain": {d: dict(c) for d, c in by_task_dom.items()},
      "warnings": len(warnings), "domain_scores": domain_scores, "domain_tasks": domain_tasks,
      "top_failures": top, "top_failure": top_failure, "would_abort": aborts,
      "cost_by_role_usd": dict(cost_role) if cost_known else NA,
      "cost_total_usd": total if cost_known else NA, "unit_checker_share": uc_share,
  }


def fmt(x, pct=False):
  if x is None or x == NA:
    return NA
  if pct:
    return f"{100 * x:.1f} %"
  return f"{x:.3f}" if isinstance(x, float) else str(x)


def matrix(title, data):
  cols = [c for c in CATEGORIES if any(c in v for v in data.values())]
  if not cols:
    return f"{title}\n\nkeine Fehler-Events.\n"
  rows = sorted(data)
  out = [title, "", "| Fachgebiet | " + " | ".join(cols) + " | Summe |",
         "|---|" + "---:|" * (len(cols) + 1)]
  for d in rows:
    vals = [data[d].get(c, 0) for c in cols]
    out.append(f"| {d} | " + " | ".join(str(v) for v in vals) + f" | {sum(vals)} |")
  return "\n".join(out) + "\n"


def to_markdown(r):
  lines = [f"# Fehlerbericht {r['run']}", ""]
  if not r["has_traces"]:
    lines += ["Keine Traces für diesen Lauf (Harness ohne Trace-Ausgabe). (a), (c), (d), (e): n/a.", ""]
  lines += [matrix("## (a) Fachgebiet × Fehlerkategorie\n\nFachgebiet des Experiments "
                   "(vom LAB_PLANNER vergeben; Planner/Integrator/Verifier = general):",
                   r["failures_by_experiment_discipline"]),
            matrix("Nach Fachgebiet des Tasks (eval/dev_set.yaml):", r["failures_by_task_domain"]),
            f"Warnungen (range_check, sperren nicht): {r['warnings']}", "",
            "## (b) Score pro Fachgebiet", "",
            "| Fachgebiet | Tasks | Score |", "|---|---:|---:|"]
  for d in DOMAINS:
    lines.append(f"| {d} | {r['domain_tasks'][d]} | {fmt(r['domain_scores'][d])} |")
  lines += ["", "## (c) Häufigste Fehler pro Fachgebiet", ""]
  if not r["top_failures"]:
    lines.append(NA)
  for d, items in sorted(r["top_failures"].items()):
    lines.append(f"**{d}**")
    lines.append("")
    for i in items:
      lines.append(f"- `{i['category']}` × {i['count']} — z. B. Task `{i['task']}`, "
                   f"Experiment `{i['experiment']}`: {i['excerpt']} ([{i['ref']}]({i['ref']}))")
    lines.append("")
  lines += ["## (d) Budget-Regel", "",
            f"Experimente gesamt: {r['n_experiments']}; die Regel hätte {len(r['would_abort'])} "
            "abgebrochen (gemessen, nicht abgebrochen).", ""]
  if r["would_abort"]:
    lines += ["| Task | Experiment | Fachgebiet | Grund | Ergebnis | in Hypothese | Task-Score |",
              "|---|---|---|---|---|---|---:|"]
    for a in r["would_abort"]:
      lines.append(f"| {a['task']} | {a['experiment']} | {a['discipline']} | {a['reason']} | "
                   f"{a['status']} | {a['in_hypothesis']} | {fmt(a['task_score'])} |")
    lines.append("")
  lines += ["## (e) UNIT_CHECKER-Kosten", "",
            f"Anteil an den Gesamtkosten: {fmt(r['unit_checker_share'], pct=True)} "
            f"(gesamt {fmt(r['cost_total_usd'])} USD, aus den Preisen in config/prices.json)", ""]
  if isinstance(r["cost_by_role_usd"], dict):
    lines += ["| Rolle | Kosten (USD) |", "|---|---:|"]
    for role, c in sorted(r["cost_by_role_usd"].items(), key=lambda x: -x[1]):
      lines.append(f"| {role} | {c:.4f} |")
  return "\n".join(lines) + "\n"


def write(run_dir):
  run_dir = pathlib.Path(run_dir)
  r = build(run_dir)
  (run_dir / "failures.json").write_text(json.dumps(r, indent=1, ensure_ascii=False, default=str) + "\n")
  (run_dir / "failures.md").write_text(to_markdown(r))
  return r


def main():
  if len(sys.argv) != 2:
    sys.exit(__doc__)
  r = write(sys.argv[1])
  print(f"wrote {sys.argv[1]}/failures.md ({r['n_events']} events, "
        f"{sum(sum(v.values()) for v in r['failures_by_experiment_discipline'].values())} failures)")


if __name__ == "__main__":
  main()
