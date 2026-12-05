"""Runs calculations.md in the task container (copied there by the controller).

Usage: python3 calc_runner.py calculations.md calc_results.json WORKDIR [REFS]

calculations.md holds small, independent sections

    ## C3: Design wind pressure
    depends: C1, C2
    timeout: 120            (optional, seconds, default 120, at most 600)
    <explanation: method, source, units, assumptions>
    ```python
    from wind import gust_factor          # helpers from lib/wind.py
    q = R["C1"]["qz_kpa"] * gust_factor(R["C2"]["exposure"])
    result = {"p_kpa": q}
    ```

Modular by design:
- every block runs in its own Python process with its own timeout, so a crash
  or a hang stops only that calculation and the ones depending on it;
- R holds only the results of the calculations on the depends line;
- each result is kept in intermediate/C<n>.json; a block whose code and
  inputs are unchanged is not run again (cached), so a run only redoes what
  changed. REFS (e.g. "C5,C7") forces those and everything depending on them;
- shared code lives in lib/*.py next to calculations.md (importable; a change
  there reruns everything);
- a block has at most MAX_LINES lines: split bigger steps;
- a block that writes files lists them in result["files"]; it runs again if
  one of them is missing.
Writes calc_results.json and prints one line per calculation.
"""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time

HEAD = re.compile(r"^##\s+(C\d+)\b[ \t:.\-]*(.*)$", re.M)
DEPENDS = re.compile(r"^depends:[ \t]*(.*)$", re.M | re.I)
TIMEOUT = re.compile(r"^timeout:[ \t]*(\d+)", re.M | re.I)
CODE = re.compile(r"```python[ \t]*\n(.*?)```", re.S)
MAX_LINES = int(os.environ.get("CALC_MAX_LINES") or 300)  # code lines per block
DEFAULT_TIMEOUT, MAX_TIMEOUT = 120, 600
MARK = "@@CALC_RESULT@@ "


def parse(text):
  heads = list(HEAD.finditer(text))
  calcs, problems = {}, []
  for i, m in enumerate(heads):
    body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
    ref = m.group(1)
    if ref in calcs:
      problems.append(f"{ref} is defined twice; the second one is ignored")
      continue
    d, t = DEPENDS.search(body), TIMEOUT.search(body)
    calcs[ref] = {"title": m.group(2).strip(),
                  "depends": re.findall(r"C\d+", d.group(1)) if d else [],
                  "timeout": min(int(t.group(1)), MAX_TIMEOUT) if t else DEFAULT_TIMEOUT,
                  "code": "\n".join(CODE.findall(body))}
    if not d:
      problems.append(f"{ref} has no depends line (write `depends: -` if it needs none)")
    if not calcs[ref]["code"].strip():
      problems.append(f"{ref} has no ```python block")
  return calcs, problems


def order(calcs):
  """Refs in file order, each after its dependencies (a cycle is reported by run())."""
  done, out, stack = set(), [], set()

  def visit(ref):
    if ref in done or ref not in calcs or ref in stack:
      return
    stack.add(ref)
    for d in calcs[ref]["depends"]:
      visit(d)
    stack.discard(ref)
    done.add(ref)
    out.append(ref)

  for ref in calcs:
    visit(ref)
  return out


def dependents(calcs, refs):
  """`refs` and every calculation that depends on them, directly or not."""
  out, grew = set(refs), True
  while grew:
    grew = False
    for ref, c in calcs.items():
      if ref not in out and out.intersection(c["depends"]):
        out.add(ref)
        grew = True
  return out


class Refs(dict):
  def __init__(self, ref, data):
    super().__init__(data)
    self.ref = ref

  def __missing__(self, key):
    raise KeyError(f"{key} is not on the depends line of {self.ref}; add it there")


def safe(v):
  try:
    json.dumps(v, allow_nan=False)
    return v
  except (TypeError, ValueError):
    pass
  if isinstance(v, dict):
    return {str(k): safe(x) for k, x in v.items()}
  if isinstance(v, (list, tuple)):
    return [safe(x) for x in v]
  if hasattr(v, "tolist"):
    return safe(v.tolist())
  try:
    f = float(v)
    return f if math.isfinite(f) else str(f)
  except (TypeError, ValueError):
    return str(v)


def child():
  """One calculation in its own process: JSON job on stdin, result line on stdout."""
  job = json.loads(sys.stdin.read())
  if job["lib"]:
    sys.path.insert(0, job["lib"])
  ns = {"R": Refs(job["ref"], job["R"]), "WORKDIR": job["workdir"], "math": math,
        "result": None, "__name__": "__calc__"}
  try:
    exec(compile(job["code"], f"<{job['ref']}>", "exec"), ns)  # noqa: S102
    if not isinstance(ns.get("result"), dict):
      raise TypeError(f"{job['ref']} must set result = {{...}} (a dict of named values)")
    out = {"ok": True, "result": safe(ns["result"])}
  except Exception as exc:  # noqa: BLE001  the calculation's own error
    import traceback
    tb = traceback.format_exc().strip().splitlines()
    out = {"ok": False, "error": f"{type(exc).__name__}: {exc}", "trace": "\n".join(tb[-6:])}
  sys.stdout.flush()
  print("\n" + MARK + json.dumps(out, ensure_ascii=False))


def execute(ref, c, deps, workdir, lib):
  job = {"ref": ref, "code": c["code"], "R": deps, "workdir": workdir, "lib": lib}
  try:
    p = subprocess.run([sys.executable, os.path.abspath(__file__), "--child"],
                       input=json.dumps(job), capture_output=True, text=True,
                       timeout=c["timeout"], cwd=workdir if os.path.isdir(workdir) else None)
  except subprocess.TimeoutExpired:
    return {"ok": False, "error": f"timed out after {c['timeout']} s (split it or set a "
            "`timeout:` line)"}, ""
  text = p.stdout
  head, _, tail = text.rpartition(MARK)
  if not tail:
    return {"ok": False, "error": f"crashed (exit {p.returncode}): {p.stderr.strip()[-500:]}"}, text
  return json.loads(tail), head + (p.stderr[-1000:] if p.stderr else "")


def lib_hash(lib):
  """Hash of every lib/*.py: a changed helper invalidates every cached result."""
  h = hashlib.sha256()
  if lib and os.path.isdir(lib):
    for name in sorted(os.listdir(lib)):
      if name.endswith(".py"):
        with open(os.path.join(lib, name), "rb") as f:
          h.update(name.encode() + b"\0" + f.read())
  return h.hexdigest()


def cache_key(c, deps, lib_digest=""):
  blob = json.dumps({"code": c["code"], "deps": deps, "lib": lib_digest}, sort_keys=True,
                    ensure_ascii=False)
  return hashlib.sha256(blob.encode()).hexdigest()


def verifiable(result):
  """Whether a result holds something to check: a number, or files it wrote."""
  def has_number(v):
    if isinstance(v, bool):
      return False
    if isinstance(v, (int, float)):
      return True
    if isinstance(v, dict):
      return any(has_number(x) for x in v.values())
    if isinstance(v, (list, tuple)):
      return any(has_number(x) for x in v)
    return False
  files = result.get("files") if isinstance(result, dict) else None
  return has_number(result) or bool(files)


def files_present(result):
  files = result.get("files") if isinstance(result, dict) else None
  return all(os.path.exists(f) for f in files) if isinstance(files, list) else True


def run(text, workdir, rd=None, refs=None):
  """Runs the calculations; intermediate results live in rd/intermediate (no cache if rd is None)."""
  calcs, problems = parse(text)
  seq = order(calcs)
  force = dependents(calcs, refs) if refs else set()
  cache_dir = os.path.join(rd, "intermediate") if rd else None
  lib = os.path.join(rd, "lib") if rd else ""
  if cache_dir:
    os.makedirs(cache_dir, exist_ok=True)
  digest = lib_hash(lib)
  results = {}
  for ref in seq:
    c = calcs[ref]
    rec = {"title": c["title"], "depends": c["depends"], "status": "ok", "result": None,
           "stdout": "", "error": "", "cached": False}
    results[ref] = rec
    missing = [d for d in c["depends"] if d not in calcs]
    cycle = [d for d in c["depends"] if d in calcs and d not in results]
    bad = [d for d in c["depends"] if d in results and results[d]["status"] != "ok"]
    lines = len([l for l in c["code"].splitlines() if l.strip()])
    if missing:
      rec.update(status="error", error=f"unknown dependency {', '.join(missing)}")
      continue
    if cycle:
      rec.update(status="error", error=f"dependency cycle through {', '.join(cycle)}")
      problems.append(f"{ref} and {', '.join(cycle)} depend on each other (cycle)")
      continue
    if bad:
      rec.update(status="skipped", error=f"{', '.join(bad)} did not run")
      continue
    if lines > MAX_LINES:
      rec.update(status="error", error=f"{lines} code lines (max {MAX_LINES}): split it into "
                 "smaller calculations or move helpers to lib/")
      continue
    deps = {d: results[d]["result"] for d in c["depends"]}
    key = cache_key(c, deps, digest)
    path = os.path.join(cache_dir, f"{ref}.json") if cache_dir else None
    if path and ref not in force and os.path.exists(path):
      with open(path, encoding="utf-8") as f:
        old = json.load(f)
      if old.get("key") == key and files_present(old.get("result")):
        rec.update(result=old["result"], cached=True, stdout=old.get("stdout", ""))
        continue
    t0 = time.time()
    out, stdout = execute(ref, c, deps, workdir, lib)
    rec["seconds"] = round(time.time() - t0, 2)
    rec["stdout"] = stdout.strip()[-2000:]
    if out.get("ok"):
      rec["result"] = out["result"]
      if path:
        with open(path, "w", encoding="utf-8") as f:
          json.dump({"key": key, "result": out["result"], "stdout": rec["stdout"]}, f,
                    ensure_ascii=False)
    else:
      rec.update(status="error", error=out.get("error", "failed"), trace=out.get("trace", ""))
  for ref in seq:
    r = results[ref]
    if r["status"] == "ok" and not verifiable(r["result"]):
      problems.append(f"{ref} gives no verifiable result: put named numbers with units (or the "
                      "paths of the files it wrote, result['files']) into result")
  return {"order": seq, "calcs": results, "problems": problems}


def summary(data, width=400):
  lines = []
  for ref in data["order"]:
    r = data["calcs"][ref]
    dep = ",".join(r["depends"]) or "-"
    if r["status"] == "ok":
      val = json.dumps(r["result"], ensure_ascii=False)
      val = val if len(val) <= width else val[:width] + " ..."
      tag = "cached " if r.get("cached") else "ok     "
      lines.append(f"{ref} {tag} [{dep}] {r['title']}: {val}")
    else:
      lines.append(f"{ref} {r['status']:7} [{dep}] {r['title']}: {r['error']}")
  for p in data["problems"]:
    lines.append(f"problem: {p}")
  if not data["calcs"]:
    lines.append("problem: no `## C<n>: title` sections found in this calculations.md "
                 "(is it the one in the research folder?)")
  ok = sum(r["status"] == "ok" for r in data["calcs"].values())
  cached = sum(bool(r.get("cached")) for r in data["calcs"].values())
  lines.append(f"{ok}/{len(data['calcs'])} calculations ok ({cached} cached)")
  return "\n".join(lines)


def main():
  if sys.argv[1:2] == ["--child"]:
    child()
    return
  src, dest, workdir = sys.argv[1:4]
  refs = re.findall(r"C\d+", sys.argv[4]) if len(sys.argv) > 4 else []
  rd = os.path.dirname(os.path.abspath(src))
  with open(src, encoding="utf-8") as f:
    data = run(f.read(), workdir, rd=rd, refs=refs)
  with open(dest, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=1, ensure_ascii=False)
  print(summary(data))
  for ref in data["order"]:
    if data["calcs"][ref].get("trace"):
      print(f"\n--- {ref} traceback\n{data['calcs'][ref]['trace']}")


if __name__ == "__main__":
  main()
