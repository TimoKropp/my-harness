"""Running a workspace state in the task container.

The workspace (git) lives in the serve container; the project files, Python
and its packages live in the task container. To run a candidate, its files are
copied to <task_tmp>/<run>/<label>/ in the task container; solution/run.py
writes every deliverable to $OUT_DIR/<absolute target path>; eval.py and the
attacks read $OUT_DIR. Publishing copies $OUT_DIR/<target> to <target>.
"""

import json
import re
import shlex

import taskbridge

SYNC_PATHS = ("task.md", "spec.md", "eval.py", "tests/", "solution/", "attacks/")
MAX_FILE = 4 << 20


def parse_deliverables(spec_text):
  """Absolute paths in the ```deliverables block of spec.md."""
  m = re.search(r"```deliverables\s*\n(.*?)```", spec_text or "", re.S)
  if not m:
    return []
  return [l.strip() for l in m.group(1).splitlines() if l.strip().startswith("/")]


def deliverables_from_instruction(text, workdir):
  """Absolute file paths (with an extension) under workdir named in the task."""
  found = []
  for p in re.findall(r"(?<![\w.~])(/[\w.\-/]+\.[A-Za-z0-9]{1,6})\b", text or ""):
    if workdir and workdir != "/" and p.startswith(workdir.rstrip("/") + "/") and p not in found:
      found.append(p)
  return found


def last_json(text):
  for line in reversed((text or "").strip().splitlines()):
    line = line.strip()
    if line.startswith("{"):
      try:
        return json.loads(line)
      except ValueError:
        continue
  return None


class TaskBox:
  def __init__(self, session, cfg, run_id):
    self.s = session
    self.cfg = cfg
    self.base = f"{cfg['task_tmp'].rstrip('/')}/{run_id}"
    self.workdir = session.workdir

  def dir(self, label):
    return f"{self.base}/{label}"

  async def sh(self, command, timeout):
    try:
      r = await self.s.exec(command, timeout_sec=min(int(timeout), 600))
    except taskbridge.TaskError as exc:
      return {"exit_code": -1, "output": f"error: {exc}"}
    return r

  async def sync(self, label, tree):
    """Copies the workspace files (a folder on disk) to the task container."""
    d = self.dir(label)
    await self.sh(f"rm -rf {shlex.quote(d)} && mkdir -p {shlex.quote(d)}/out", 60)
    n = 0
    for p in sorted(tree.rglob("*")):
      rel = p.relative_to(tree).as_posix()
      if not p.is_file() or rel.startswith(".git") or "/.git" in rel:
        continue
      if not any(rel == s or rel.startswith(s) for s in SYNC_PATHS):
        continue
      if p.stat().st_size > MAX_FILE:
        continue
      await self.s.write_file(f"{d}/{rel}", p.read_bytes())
      n += 1
    return n

  def env(self, label):
    d = self.dir(label)
    return (f"cd {shlex.quote(d)} && export OUT_DIR={shlex.quote(d + '/out')} "
            f"PROJECT_DIR={shlex.quote(self.workdir)} && ")

  async def run_solution(self, label):
    t = self.cfg["solution_timeout_sec"]
    r = await self.sh(self.env(label) + f"timeout {t} python3 solution/run.py 2>&1 | tail -c 6000; "
                      "echo \"EXIT ${PIPESTATUS[0]}\"", t + 30)
    out = r.get("output", "")
    m = re.search(r"EXIT (-?\d+)\s*$", out)
    return {"exit_code": int(m.group(1)) if m else r.get("exit_code", -1), "output": out}

  async def run_eval(self, label):
    t = self.cfg["eval_timeout_sec"]
    r = await self.sh(self.env(label) + f"timeout {t} python3 eval.py 2>&1 | tail -c 20000", t + 30)
    res = last_json(r.get("output", ""))
    ok = isinstance(res, dict) and isinstance(res.get("gate"), bool)
    return {"ok": ok, "gate": bool(ok and res["gate"]),
            "values": res.get("values", {}) if ok and isinstance(res.get("values"), dict) else {},
            "checks": res.get("checks", []) if ok else [],
            "output": r.get("output", "")[-3000:]}

  async def run_attacks(self, label):
    t = self.cfg["attack_timeout_sec"]
    r = await self.sh(self.env(label) + "for f in attacks/*.py; do [ -e \"$f\" ] || continue; "
                      f"msg=$(timeout {t} python3 \"$f\" 2>&1); rc=$?; "
                      "msg=$(printf '%s' \"$msg\" | tail -c 300 | tr '\\n' ' '); "
                      "echo \"ATTACK $f $rc $msg\"; done", 600)
    res = {}
    for line in r.get("output", "").splitlines():
      m = re.match(r"ATTACK (\S+) (\d+) ?(.*)", line)
      if m:
        res[m.group(1)] = {"survived": m.group(2) == "0", "message": m.group(3)[:300]}
    return res

  async def outputs(self, label):
    r = await self.sh(f"cd {shlex.quote(self.dir(label))}/out 2>/dev/null && "
                      "find . -type f -printf '%s %p\\n' | head -200", 60)
    files = []
    for line in r.get("output", "").splitlines():
      size, _, path = line.partition(" ")
      if path.startswith("./") and size.isdigit():
        files.append(("/" + path[2:], int(size)))
    return files

  async def publish(self, label, deliverables):
    """Copies the candidate's outputs to their targets.

    Allowed targets: the declared deliverables and anything under workdir.
    """
    root = self.workdir.rstrip("/")
    allowed = set(deliverables)
    done = []
    for target, _ in await self.outputs(label):
      if target in allowed or (root and target.startswith(root + "/")):
        src = f"{self.dir(label)}/out{target}"
        q = shlex.quote
        r = await self.sh(f"mkdir -p {q(target.rsplit('/', 1)[0] or '/')} && cp {q(src)} {q(target)}", 120)
        if r.get("exit_code") == 0:
          done.append(target)
    return done
