"""Scenario runner: one model, many cases, invariant checks and an independent reference.

Runs in the task container (standard library only). Usage:
  python3 scenarios.py run DIR [--only ID,ID]   run the cases (cached), check, write results
  python3 scenarios.py status DIR [--json]      what is stale or failing, without running
  python3 scenarios.py case DIR ID              one case: inputs, outputs, reference, checks

DIR/spec.json:
  {"model": "python3 model.py",           # reads one case as JSON on stdin, prints JSON outputs
   "reference": "python3 simple.py",      # optional but required by the finish gate: a simpler
                                          # independent method with the same output names
   "cases": "cases.json",                 # a list of {"id": ..., inputs...}, or the list itself
   "depends": ["lib.py", "data.json"],    # more files whose change must rerun the cases
   "invariants": [{"name": "...", "kind": "conservation|limit|monotonic|convergence|other",
                   "expr": "python expression over inp, out, ref"}],
   "agree": [{"output": "reaction", "rel_tol": 0.35, "abs_tol": 0.5}],
   "timeout": 300, "workers": 4}

Outputs are scalars, lists or dicts of scalars (one level deep), e.g. {"reaction": {"N1": 17.4}}.
Commands run with DIR as the working directory; files named in them, and "depends", are hashed
into each case's cache key, so editing the model reruns every case and nothing else does.
Writes DIR/results.json (every case: inputs, outputs, reference), DIR/results.csv (one row per
case, output and key), DIR/governing.json (per output and key: the case with the largest
magnitude) and DIR/checks.json. Deliverables should be built from results.json.
"""

import concurrent.futures
import csv
import hashlib
import json
import math
import os
import shlex
import subprocess
import sys
import time

KINDS = ("conservation", "limit", "monotonic", "convergence", "other")
REPORT_LINES = 60


class SpecError(Exception):
  pass


# -- spec and cases -----------------------------------------------------------------
def load_spec(d):
  path = os.path.join(d, "spec.json")
  if not os.path.exists(path):
    raise SpecError(f"{path} does not exist")
  try:
    spec = json.load(open(path))
  except ValueError as exc:
    raise SpecError(f"spec.json is not valid JSON: {exc}")
  if not isinstance(spec, dict) or not spec.get("model"):
    raise SpecError('spec.json needs at least "model" and "cases"')
  cases = spec.get("cases")
  if isinstance(cases, str):
    cpath = os.path.join(d, cases)
    try:
      cases = json.load(open(cpath))
    except (OSError, ValueError) as exc:
      raise SpecError(f"cases file {cases}: {exc}")
  if not isinstance(cases, list) or not cases:
    raise SpecError('"cases" must be a non-empty list or a JSON file holding one')
  ids = []
  for n, c in enumerate(cases):
    if not isinstance(c, dict) or "id" not in c:
      raise SpecError(f"case {n} has no \"id\"")
    ids.append(str(c["id"]))
  dup = sorted({i for i in ids if ids.count(i) > 1})
  if dup:
    raise SpecError(f"duplicate case ids: {dup}")
  for inv in spec.get("invariants", []):
    if not inv.get("name") or not inv.get("expr"):
      raise SpecError(f"invariant without name or expr: {inv}")
  return spec, cases


def command_files(d, cmd):
  out = []
  for tok in shlex.split(cmd or ""):
    p = tok if os.path.isabs(tok) else os.path.join(d, tok)
    if os.path.isfile(p):
      out.append(p)
  return out


def code_digest(d, spec, which):
  h = hashlib.sha256()
  h.update((spec.get(which) or "").encode())
  for p in sorted(set(command_files(d, spec.get(which)) + [
      p if os.path.isabs(p) else os.path.join(d, p) for p in spec.get("depends", [])])):
    h.update(p.encode())
    try:
      h.update(open(p, "rb").read())
    except OSError:
      h.update(b"<missing>")
  return h.hexdigest()


def case_key(digest, case):
  return hashlib.sha256((digest + json.dumps(case, sort_keys=True)).encode()).hexdigest()[:24]


# -- running ------------------------------------------------------------------------
def parse_json(text):
  text = text.strip()
  try:
    return json.loads(text)
  except ValueError:
    pass
  for line in reversed(text.splitlines()):  # the last JSON line, after any prints
    line = line.strip()
    if line.startswith("{"):
      try:
        return json.loads(line)
      except ValueError:
        continue
  raise ValueError("no JSON object in the output")


def run_one(d, cmd, case, timeout):
  t = time.time()
  try:
    r = subprocess.run(cmd, shell=True, cwd=d, input=json.dumps(case), capture_output=True,
                       text=True, timeout=timeout)
  except subprocess.TimeoutExpired:
    return {"error": f"timed out after {timeout} s"}
  if r.returncode != 0:
    return {"error": f"exit {r.returncode}: {(r.stderr or r.stdout)[-1500:]}"}
  try:
    out = parse_json(r.stdout)
  except ValueError as exc:
    return {"error": f"{exc}; stdout ends: {r.stdout[-500:]!r}"}
  if not isinstance(out, dict):
    return {"error": "the output must be a JSON object"}
  return {"outputs": out, "sec": round(time.time() - t, 2)}


def cached_run(d, which, cmd, digest, case, timeout):
  cache = os.path.join(d, ".cache", which)
  os.makedirs(cache, exist_ok=True)
  path = os.path.join(cache, case_key(digest, case) + ".json")
  if os.path.exists(path):
    res = json.load(open(path))
    res["cached"] = True
    return res
  res = run_one(d, cmd, case, timeout)
  if "outputs" in res:
    json.dump(res, open(path, "w"))
  res["cached"] = False
  return res


# -- checks -------------------------------------------------------------------------
class Obj(dict):
  """A dict whose keys also read as attributes (out.reaction as well as out['reaction'])."""

  def __getattr__(self, k):
    try:
      return self[k]
    except KeyError:
      raise AttributeError(k)


def wrap(v):
  if isinstance(v, dict):
    return Obj({k: wrap(x) for k, x in v.items()})
  if isinstance(v, list):
    return [wrap(x) for x in v]
  return v


SAFE = {"abs": abs, "max": max, "min": min, "sum": sum, "all": all, "any": any, "len": len,
        "round": round, "sorted": sorted, "float": float, "int": int, "zip": zip, "range": range,
        "list": list, "dict": dict, "math": math, "isinstance": isinstance}


def invariant(inv, case, out, ref):
  env = {"inp": wrap(case), "out": wrap(out or {}), "ref": wrap(ref or {})}
  try:
    ok = bool(eval(inv["expr"], {"__builtins__": SAFE}, env))  # noqa: S307 - the agent's own spec
    return {"ok": ok}
  except Exception as exc:  # noqa: BLE001
    return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def pairs(m, r, prefix=""):
  """(key, model value, reference value) for the numbers both outputs share."""
  if isinstance(m, dict) and isinstance(r, dict):
    for k in m:
      if k in r:
        yield from pairs(m[k], r[k], f"{prefix}{k}.")
  elif isinstance(m, list) and isinstance(r, list):
    for n, (a, b) in enumerate(zip(m, r)):
      yield from pairs(a, b, f"{prefix}{n}.")
  elif isinstance(m, (int, float)) and isinstance(r, (int, float)) and not isinstance(m, bool):
    yield prefix.rstrip(".") or "value", float(m), float(r)


def agreement(rule, out, ref):
  name = rule.get("output")
  rel, ab = float(rule.get("rel_tol", 0.25)), float(rule.get("abs_tol", 0.0))
  if out is None or ref is None or name not in out or name not in ref:
    return {"ok": False, "error": f"output {name!r} missing in model or reference"}
  bad, n = [], 0
  for key, m, r in pairs(out[name], ref[name]):
    n += 1
    diff = abs(m - r)
    if diff > ab and diff > rel * max(abs(r), 1e-12):
      bad.append({"key": key, "model": m, "reference": r,
                  "rel": round((m - r) / r, 3) if r else None})
  if n == 0:
    return {"ok": False, "error": f"no numbers of {name!r} to compare"}
  bad.sort(key=lambda b: -abs(b["rel"] or 1e9))
  return {"ok": not bad, "compared": n, "bad": bad[:5]}


# -- outputs ------------------------------------------------------------------------
def flat(v, prefix=""):
  if isinstance(v, dict):
    for k, x in v.items():
      yield from flat(x, f"{prefix}{k}.")
  elif isinstance(v, list):
    for n, x in enumerate(v):
      yield from flat(x, f"{prefix}{n}.")
  else:
    yield prefix.rstrip("."), v


def governing(results):
  gov = {}
  for cid, r in results.items():
    for name, v in (r.get("outputs") or {}).items():
      for key, x in flat(v):
        if isinstance(x, (int, float)) and not isinstance(x, bool):
          g = gov.setdefault(name, {}).setdefault(key or "value", {"case": cid, "value": x})
          if abs(x) > abs(g["value"]):
            g.update(case=cid, value=x)
  return gov


def write_outputs(d, results, checks):
  json.dump(results, open(os.path.join(d, "results.json"), "w"), indent=1)
  with open(os.path.join(d, "results.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["case", "output", "key", "value", "reference"])
    for cid, r in results.items():
      ref = r.get("reference") or {}
      for name, v in (r.get("outputs") or {}).items():
        refs = dict(flat(ref.get(name))) if name in ref else {}
        for key, x in flat(v):
          w.writerow([cid, name, key, x, refs.get(key, "")])
  json.dump(governing(results), open(os.path.join(d, "governing.json"), "w"), indent=1)
  json.dump(checks, open(os.path.join(d, "checks.json"), "w"), indent=1)


# -- commands -----------------------------------------------------------------------
def spec_warnings(spec):
  warn = []
  kinds = {i.get("kind", "other") for i in spec.get("invariants", [])}
  if "conservation" not in kinds:
    warn.append("no conservation invariant (a balance the outputs must satisfy, e.g. "
                "sum of reactions = applied load, inflow - outflow = storage change)")
  if not spec.get("reference"):
    warn.append("no reference method (a simpler independent estimate of the same outputs)")
  elif not spec.get("agree"):
    warn.append('a reference but no "agree" rules comparing it with the model')
  return warn


def run(d, only=None):
  spec, cases = load_spec(d)
  timeout = int(spec.get("timeout", 300))
  digests = {w: code_digest(d, spec, w) for w in ("model", "reference") if spec.get(w)}
  todo = [c for c in cases if not only or str(c["id"]) in only]
  jobs = {}
  with concurrent.futures.ThreadPoolExecutor(int(spec.get("workers", 4))) as ex:
    for c in todo:
      for w in digests:
        jobs[(str(c["id"]), w)] = ex.submit(cached_run, d, w, spec[w], digests[w], c, timeout)
  old = {}
  if only and os.path.exists(os.path.join(d, "results.json")):
    old = json.load(open(os.path.join(d, "results.json")))
  results, checks, stats = {}, {"cases": {}, "warnings": spec_warnings(spec)}, {
      "run": 0, "cached": 0, "errors": 0}
  for c in cases:
    cid = str(c["id"])
    if (cid, "model") not in jobs:
      if cid in old:
        results[cid] = old[cid]
      continue
    m = jobs[(cid, "model")].result()
    rf = jobs[(cid, "reference")].result() if (cid, "reference") in jobs else None
    stats["cached" if m.get("cached") else "run"] += 1
    rec = {"inputs": c, "outputs": m.get("outputs"), "reference": rf and rf.get("outputs")}
    if "error" in m:
      rec["error"] = m["error"]
      stats["errors"] += 1
    if rf and "error" in rf:
      rec["reference_error"] = rf["error"]
      stats["errors"] += 1
    results[cid] = rec
  for cid, rec in results.items():
    cc = {}
    if rec.get("outputs") is not None:
      for inv in spec.get("invariants", []):
        cc[inv["name"]] = dict(invariant(inv, rec["inputs"], rec["outputs"], rec.get("reference")),
                               kind=inv.get("kind", "other"))
      if rec.get("reference") is not None:
        for rule in spec.get("agree", []):
          cc["agree:" + rule.get("output", "?")] = dict(
              agreement(rule, rec["outputs"], rec["reference"]), kind="agree")
    checks["cases"][cid] = cc
  checks["digest"] = digests
  checks["spec_mtime"] = os.path.getmtime(os.path.join(d, "spec.json"))
  write_outputs(d, results, checks)
  return report(spec, cases, results, checks, stats)


def failures(results, checks):
  """{check name: [(case, detail)]} and the cases whose model or reference failed to run."""
  failed, broken = {}, []
  for cid, rec in results.items():
    if rec.get("error") or rec.get("reference_error"):
      broken.append((cid, rec.get("error") or "reference: " + rec["reference_error"]))
  for cid, cc in checks.get("cases", {}).items():
    for name, r in cc.items():
      if not r.get("ok"):
        failed.setdefault(name, []).append((cid, r))
  return failed, broken


def describe(r):
  if r.get("error"):
    return r["error"]
  if r.get("bad"):
    return "; ".join(f"{b['key']}: model {b['model']:.4g} vs reference {b['reference']:.4g}"
                     + (f" ({b['rel']:+.0%})" if b.get("rel") is not None else "")
                     for b in r["bad"][:3])
  return "false"


def report(spec, cases, results, checks, stats):
  failed, broken = failures(results, checks)
  n_checks = sum(len(cc) for cc in checks["cases"].values())
  n_failed = sum(len(v) for v in failed.values())
  lines = [f"{len(results)}/{len(cases)} cases have results ({stats['run']} run, "
           f"{stats['cached']} cached, {stats['errors']} errors); "
           f"{n_checks - n_failed}/{n_checks} checks pass"]
  for cid, err in broken[:5]:
    lines.append(f"ERROR {cid}: {err[:400]}")
  for name, items in sorted(failed.items(), key=lambda kv: -len(kv[1])):
    lines.append(f"FAIL {name} ({items[0][1].get('kind')}) in {len(items)} case(s): "
                 + ", ".join(c for c, _ in items[:8]) + (" ..." if len(items) > 8 else ""))
    for cid, r in items[:2]:
      lines.append(f"  {cid}: {describe(r)[:300]}")
  for w in checks.get("warnings", []):
    lines.append(f"WARNING: {w}")
  if not failed and not broken and not checks.get("warnings"):
    lines.append("all checks pass; build the deliverables from results.json / governing.json")
  lines.append("written: results.json, results.csv, governing.json, checks.json")
  return "\n".join(lines[:REPORT_LINES]), not failed and not broken


def status(d):
  """What a finish gate needs: problems that remain, without running anything."""
  try:
    spec, cases = load_spec(d)
  except SpecError as exc:
    return {"exists": os.path.exists(os.path.join(d, "spec.json")), "problems": [str(exc)]}
  problems = []
  cpath = os.path.join(d, "checks.json")
  if not os.path.exists(cpath) or not os.path.exists(os.path.join(d, "results.json")):
    return {"exists": True, "problems": ["the cases have not been run (Scenarios action=run)"]}
  checks = json.load(open(cpath))
  results = json.load(open(os.path.join(d, "results.json")))
  digests = {w: code_digest(d, spec, w) for w in ("model", "reference") if spec.get(w)}
  if digests != checks.get("digest") or os.path.getmtime(
      os.path.join(d, "spec.json")) > checks.get("spec_mtime", 0):
    problems.append("results are stale: the model, reference or spec changed since the last run")
  missing = [str(c["id"]) for c in cases if str(c["id"]) not in results]
  if missing:
    problems.append(f"{len(missing)} case(s) without results: {missing[:8]}")
  failed, broken = failures(results, checks)
  for cid, err in broken[:5]:
    problems.append(f"case {cid} failed to run: {err[:200]}")
  for name, items in failed.items():
    kind = items[0][1].get("kind")
    if kind in ("conservation", "agree", "limit", "convergence", "monotonic", "other"):
      problems.append(f"check {name} ({kind}) fails in {len(items)} case(s), e.g. "
                      f"{items[0][0]}: {describe(items[0][1])[:200]}")
  problems += spec_warnings(spec)
  return {"exists": True, "problems": problems, "results_mtime": os.path.getmtime(
      os.path.join(d, "results.json"))}


def show_case(d, cid):
  results = json.load(open(os.path.join(d, "results.json")))
  checks = json.load(open(os.path.join(d, "checks.json")))
  if cid not in results:
    return f"no case {cid!r}; cases: {list(results)[:40]}"
  return json.dumps({"case": results[cid], "checks": checks["cases"].get(cid)}, indent=1)[:20000]


def main(argv):
  if len(argv) < 3 or argv[1] not in ("run", "status", "case"):
    print(__doc__)
    return 2
  d = os.path.abspath(argv[2])
  try:
    if argv[1] == "run":
      only = None
      if "--only" in argv:
        only = set(argv[argv.index("--only") + 1].split(","))
      text, ok = run(d, only)
      print(text)
      return 0 if ok else 1
    if argv[1] == "status":
      st = status(d)
      print(json.dumps(st) if "--json" in argv else "\n".join(st["problems"]) or "no problems")
      return 0
    print(show_case(d, argv[3] if len(argv) > 3 else ""))
    return 0
  except SpecError as exc:
    print(f"spec error: {exc}")
    return 2


if __name__ == "__main__":
  sys.exit(main(sys.argv))
