"""Runs calculations.md in the task container (copied there by the controller).

Usage: python3 calc_runner.py calculations.md calc_results.json WORKDIR

calculations.md holds sections

    ## C3: Design wind pressure
    depends: C1, C2
    <explanation: method, source, units, assumptions>
    ```python
    q = R["C1"]["qz_kpa"] * R["C2"]["gcp"]
    result = {"p_kpa": q}
    ```

Every block runs in dependency order, in its own namespace with R (the results
of the calculations named on its depends line, nothing else), WORKDIR and math.
It must set `result` to a dict. A failed calculation skips the ones depending
on it. Writes calc_results.json and prints one line per calculation.
"""

import contextlib
import io
import json
import math
import re
import sys
import time
import traceback

HEAD = re.compile(r"^##\s+(C\d+)\b[ \t:.\-]*(.*)$", re.M)
DEPENDS = re.compile(r"^depends:[ \t]*(.*)$", re.M | re.I)
CODE = re.compile(r"```python[ \t]*\n(.*?)```", re.S)


def parse(text):
  heads = list(HEAD.finditer(text))
  calcs, problems = {}, []
  for i, m in enumerate(heads):
    body = text[m.end(): heads[i + 1].start() if i + 1 < len(heads) else len(text)]
    ref = m.group(1)
    if ref in calcs:
      problems.append(f"{ref} is defined twice; the second one is ignored")
      continue
    d = DEPENDS.search(body)
    calcs[ref] = {"title": m.group(2).strip(),
                  "depends": re.findall(r"C\d+", d.group(1)) if d else [],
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


def run(text, workdir):
  calcs, problems = parse(text)
  seq = order(calcs)
  results = {}
  for ref in seq:
    c = calcs[ref]
    rec = {"title": c["title"], "depends": c["depends"], "status": "ok", "result": None,
           "stdout": "", "error": ""}
    results[ref] = rec
    missing = [d for d in c["depends"] if d not in calcs]
    cycle = [d for d in c["depends"] if d in calcs and d not in results]
    bad = [d for d in c["depends"] if d in results and results[d]["status"] != "ok"]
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
    ns = {"R": Refs(ref, {d: results[d]["result"] for d in c["depends"]}),
          "WORKDIR": workdir, "math": math, "result": None, "__name__": "__calc__"}
    out = io.StringIO()
    t0 = time.time()
    try:
      with contextlib.redirect_stdout(out):
        exec(compile(c["code"], f"<{ref}>", "exec"), ns)  # noqa: S102
      if not isinstance(ns.get("result"), dict):
        raise TypeError(f"{ref} must set result = {{...}} (a dict of named values)")
      rec["result"] = safe(ns["result"])
    except Exception as exc:  # noqa: BLE001  a calculation's own error
      tb = traceback.format_exc().strip().splitlines()
      rec.update(status="error", error=f"{type(exc).__name__}: {exc}",
                 trace="\n".join(tb[-6:]))
    rec["stdout"] = out.getvalue()[-2000:]
    rec["seconds"] = round(time.time() - t0, 2)
  return {"order": seq, "calcs": results, "problems": problems}


def summary(data, width=400):
  lines = []
  for ref in data["order"]:
    r = data["calcs"][ref]
    dep = ",".join(r["depends"]) or "-"
    if r["status"] == "ok":
      val = json.dumps(r["result"], ensure_ascii=False)
      val = val if len(val) <= width else val[:width] + " ..."
      lines.append(f"{ref} ok      [{dep}] {r['title']}: {val}")
    else:
      lines.append(f"{ref} {r['status']:7} [{dep}] {r['title']}: {r['error']}")
  for p in data["problems"]:
    lines.append(f"problem: {p}")
  ok = sum(r["status"] == "ok" for r in data["calcs"].values())
  lines.append(f"{ok}/{len(data['calcs'])} calculations ok")
  return "\n".join(lines)


def main():
  src, dest, workdir = sys.argv[1:4]
  with open(src, encoding="utf-8") as f:
    data = run(f.read(), workdir)
  with open(dest, "w", encoding="utf-8") as f:
    json.dump(data, f, indent=1, ensure_ascii=False)
  print(summary(data))
  for ref in data["order"]:
    if data["calcs"][ref].get("trace"):
      print(f"\n--- {ref} traceback\n{data['calcs'][ref]['trace']}")


if __name__ == "__main__":
  main()
