"""Claude Code's tool set, executed in the task container through taskbridge.

Bash, Read, Write, Edit, Glob, Grep and TodoWrite with Claude Code's semantics:
- Bash keeps its working directory between calls; output over BASH_CHARS loses its middle.
- Read returns numbered lines (cat -n style) with offset/limit; pdf/xlsx/docx/dxf/ifc are
  read as extracted text (extract.py in the container).
- Write and Edit need a Read of the file first (if it exists) and refuse when the file
  changed since that Read; Edit replaces one exact, unique string (or all with replace_all).
- Glob lists matches newest first; Grep uses ripgrep when present, else grep.
- TodoWrite replaces the task list (content, status, activeForm).
The Task tool (subagents) lives in serve.py because it runs the agent loop.
"""

import json
import os
import re
import shlex

import taskbridge

BASH_CHARS = 30_000
READ_LINES = 2000
LINE_CHARS = 2000
GLOB_LIMIT = 100
GREP_LIMIT = 250
EXTRACT_EXT = (".pdf", ".xlsx", ".xlsm", ".docx", ".dxf", ".ifc", ".ply")
EXTRACT = "/tmp/claude-code/extract.py"  # uploaded by Tools.setup()
CWD_MARK = "__CC_CWD__"
SCENARIOS = "/tmp/claude-code/scenarios.py"  # uploaded by serve.solve()
SCENARIO_DIR = "/tmp/claude-code/scenarios"  # spec.json, cases, results.json, checks.json
SCRIPT_DIR = "/tmp/claude-code/scripts"  # multi-line Bash commands, saved so they survive compaction
SCRIPT_MIN_LINES = 5
SCRIPTS = []  # (path, first line, exit code), all agents; shown again after a compaction
DOC_EXT = ("pdf", "xlsx", "xlsm", "docx", "csv", "dxf", "ifc", "md", "txt", "json", "xml", "ply")
DOC_PATH = re.compile(r"[\w./\-]+\.(?:" + "|".join(DOC_EXT) + r")\b")
HARNESS_TMP = "/tmp/claude-code/"  # harness scratch files are not task documents
OPENED = {}  # document path -> times opened (Read, or named in a Bash command), all agents


def schema(name, description, required, /, **props):
  """OpenAI function tool with JSON-schema properties (dicts) and required names."""
  return {"type": "function", "function": {
      "name": name, "description": description,
      "parameters": {"type": "object", "properties": props, "required": list(required)}}}


S, I, B = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}

SCHEMAS = {
    "Bash": schema(
        "Bash", "Run a bash command in the task container. The working directory persists "
        "between calls. Timeout in seconds (default 120, max 600). Output over 30000 characters "
        "loses its middle. Use Read/Glob/Grep instead of cat/find/grep where they fit.",
        ["command"], command=S, timeout=I, description=S),
    "Read": schema(
        "Read", "Read a file: numbered lines (cat -n style), up to 2000 lines from `offset` "
        "(1-based). PDF, xlsx, docx, dxf and ifc files are read as extracted text. Read a file "
        "before you Write or Edit it.", ["file_path"], file_path=S, offset=I, limit=I),
    "Write": schema(
        "Write", "Create or overwrite a file (parent folders are created). An existing file must "
        "have been Read first. Prefer Edit for changes to an existing file.",
        ["file_path", "content"], file_path=S, content=S),
    "Edit": schema(
        "Edit", "Replace exact text in a file you have Read. old_string must occur exactly once "
        "unless replace_all is true; copy it exactly, without the line-number prefix.",
        ["file_path", "old_string", "new_string"], file_path=S, old_string=S, new_string=S,
        replace_all=B),
    "Glob": schema(
        "Glob", "Find files by glob pattern (e.g. **/*.xlsx), newest first, at most 100.",
        ["pattern"], pattern=S, path=S),
    "Grep": schema(
        "Grep", "Search file contents with a regular expression. output_mode: files_with_matches "
        "(default), content (matching lines with numbers) or count. glob filters files "
        "(e.g. *.md); -i ignores case; context lines with context.",
        ["pattern"], pattern=S, path=S, glob=S, output_mode=S, context=I, head_limit=I,
        **{"-i": B}),
    "TodoWrite": schema(
        "TodoWrite", "Replace your task list. Use it for every task with 3 or more steps: plan, "
        "mark one item in_progress before you start it and completed right after. "
        "status: pending | in_progress | completed.",
        ["todos"], todos={"type": "array", "items": {"type": "object", "properties": {
            "content": S, "status": S, "activeForm": S}, "required": ["content", "status"]}}),
    "Scenarios": schema(
        "Scenarios", "Run an analysis model over every case the task names, check it, and keep "
        "one results file the deliverables are built from. Set it up in " + SCENARIO_DIR + ": "
        "spec.json {\"model\": \"python3 model.py\" (reads one case as JSON on stdin, prints "
        "a JSON object of outputs: numbers, lists or dicts of numbers), \"reference\": \"python3 "
        "simple.py\" (a deliberately simpler independent method giving the same output names), "
        "\"cases\": \"cases.json\" (a list of {\"id\": ..., inputs}), \"depends\": [other "
        "files the model uses], \"invariants\": [{\"name\", \"kind\": conservation | limit | "
        "monotonic | convergence | other, \"expr\": a Python expression over inp, out, ref}], "
        "\"agree\": [{\"output\", \"rel_tol\", \"abs_tol\"}]}. Commands run in that folder. "
        "action run: runs the cases in parallel (cached: only cases whose model or inputs "
        "changed rerun; `only` limits to comma-separated ids), evaluates every invariant and "
        "agreement, writes results.json, results.csv, governing.json (largest magnitude per "
        "output and key, with its case) and checks.json, and reports the failures. action "
        "status: what is stale or failing. action case: one case in full (`id`).",
        ["action"], action=S, id=S, only=S),
}
READ_ONLY = {"Read", "Glob", "Grep"}  # safe to run concurrently


def clip(text, n=BASH_CHARS):
  if len(text) <= n:
    return text
  half = n // 2
  return f"{text[:half]}\n[... {len(text) - n} characters truncated ...]\n{text[-half:]}"


def script_title(command):
  """A short label: the first comment, else the first line that does something."""
  lines = [l.strip() for l in command.splitlines() if l.strip()]
  for l in lines:
    if l.startswith("#") and len(l) > 3 and not l.startswith("#!"):
      return l.lstrip("# ")[:80]
  for l in lines:
    if not l.startswith(("cd ", "import ", "from ")) and l not in ('python3 -c "', "python3 -c '"):
      return l[:80]
  return lines[0][:80] if lines else ""


def numbered(text, offset=1, limit=READ_LINES):
  lines = text.splitlines()
  start = max(1, int(offset or 1))
  part = lines[start - 1:start - 1 + int(limit or READ_LINES)]
  out = [f"{n:>6}\t{(l if len(l) <= LINE_CHARS else l[:LINE_CHARS] + '…')}"
         for n, l in enumerate(part, start)]
  more = len(lines) - (start - 1 + len(part))
  if more > 0:
    out.append(f"[... {more} more lines; Read again with offset={start + len(part)}]")
  return "\n".join(out) if out else "<file is empty or offset is past the end>"


class Tools:
  def __init__(self, session):
    self.s = session
    self.cwd = session.workdir or "/"
    self.read_state = {}  # absolute path -> mtime at the last Read/Write/Edit
    self.todos = []
    self.recent = []  # recently read files, newest last (re-attached after a compaction)

  async def setup(self, extract_bytes):
    await self.s.write_file(EXTRACT, extract_bytes)

  def abs(self, path):
    return os.path.normpath(path if path.startswith("/") else os.path.join(self.cwd, path))

  async def sh(self, command, timeout=120):
    try:
      return await self.s.exec(command, timeout_sec=max(1, min(int(timeout or 120), 600)))
    except taskbridge.TaskError as exc:
      return {"exit_code": -1, "output": f"error: {exc}"}

  async def mtime(self, path):
    r = await self.sh(f"stat -c %Y {shlex.quote(path)} 2>/dev/null", 30)
    out = r.get("output", "").strip()
    return out if r.get("exit_code") == 0 and out.isdigit() else None

  # -- tools ------------------------------------------------------------------
  async def save_script(self, command):
    """Multi-line commands (inline Python, heredocs) go to SCRIPT_DIR as rerunnable files."""
    if command.count("\n") + 1 < SCRIPT_MIN_LINES:
      return None
    path = f"{SCRIPT_DIR}/{len(SCRIPTS) + 1:03d}.sh"
    SCRIPTS.append([path, script_title(command), None])
    body = f"#!/bin/bash\n# saved by the harness; working directory at the time: {self.cwd}\n" \
           f"cd {shlex.quote(self.cwd)}\n{command}\n"
    try:
      await self.s.write_file(path, body)
    except taskbridge.TaskError:
      SCRIPTS.pop()
      return None
    return SCRIPTS[-1]

  def note_documents(self, text):
    for p in DOC_PATH.findall(text):
      p = self.abs(p)
      if not p.startswith(HARNESS_TMP):
        OPENED[p] = OPENED.get(p, 0) + 1

  async def Bash(self, command, timeout=120, description=""):
    self.note_documents(command)
    saved = await self.save_script(command)
    r = await self.sh(f"cd {shlex.quote(self.cwd)} 2>/dev/null; {command}\n"
                      f"__cc_status=$?; echo; echo {CWD_MARK}$(pwd); exit $__cc_status", timeout)
    out = r.get("output", "")
    head, sep, tail = out.rpartition(CWD_MARK)
    if sep:
      self.cwd = tail.strip().splitlines()[0] if tail.strip() else self.cwd
      out = head.rstrip("\n")
    note = ""
    if saved:
      saved[2] = r.get("exit_code")
      note = f"\n[command saved as {saved[0]}; rerun it with: bash {saved[0]}]"
    return clip(f"exit code {r.get('exit_code')}\n{out}") + note

  async def Scenarios(self, action, id="", only=""):
    if action not in ("run", "status", "case"):
      return "<tool_use_error>action must be run, status or case</tool_use_error>"
    cmd = f"python3 {SCENARIOS} {action} {SCENARIO_DIR}"
    if action == "case":
      cmd += f" {shlex.quote(str(id))}"
    if action == "run" and only:
      cmd += f" --only {shlex.quote(str(only))}"
    r = await self.sh(f"mkdir -p {SCENARIO_DIR}; {cmd}", 600)
    return clip(r.get("output", "") or f"exit code {r.get('exit_code')}")

  async def Read(self, file_path, offset=1, limit=READ_LINES):
    p = self.abs(file_path)
    if p.lower().endswith(EXTRACT_EXT):
      r = await self.sh(f"python3 {EXTRACT} {shlex.quote(p)}", 300)
      if r.get("exit_code") != 0 and not r.get("output"):
        return f"<tool_use_error>File does not exist or cannot be read: {p}</tool_use_error>"
      text = r.get("output", "")
    else:
      try:
        data = await self.s.read_file(p)
      except taskbridge.TaskError:
        return f"<tool_use_error>File does not exist: {p}</tool_use_error>"
      text = data.decode("utf-8", "replace")
    self.read_state[p] = await self.mtime(p)
    self.recent = [x for x in self.recent if x != p][-9:] + [p]
    if not p.startswith(HARNESS_TMP):
      OPENED[p] = OPENED.get(p, 0) + 1
    return numbered(text, offset, limit)

  async def check_fresh(self, p):
    """None if the file may be changed now, else the refusal."""
    now = await self.mtime(p)
    if now is None:
      return None  # new file
    if p not in self.read_state:
      return ("<tool_use_error>File has not been read yet. Read it first before writing to "
              "it.</tool_use_error>")
    if self.read_state[p] is not None and now != self.read_state[p]:
      return ("<tool_use_error>File has been modified since read, either by you (Bash) or "
              "another process. Read it again before writing to it.</tool_use_error>")
    return None

  async def Write(self, file_path, content):
    p = self.abs(file_path)
    refused = await self.check_fresh(p)
    if refused:
      return refused
    existed = await self.mtime(p) is not None
    await self.sh(f"mkdir -p {shlex.quote(os.path.dirname(p))}", 30)
    n = await self.s.write_file(p, content)
    self.read_state[p] = await self.mtime(p)
    return f"{'Updated' if existed else 'Created'} {p} ({n} bytes)"

  async def Edit(self, file_path, old_string, new_string, replace_all=False):
    p = self.abs(file_path)
    if await self.mtime(p) is None:
      return f"<tool_use_error>File does not exist: {p}</tool_use_error>"
    refused = await self.check_fresh(p)
    if refused:
      return refused
    if old_string == new_string:
      return "<tool_use_error>old_string and new_string are the same.</tool_use_error>"
    text = (await self.s.read_file(p)).decode("utf-8", "replace")
    n = text.count(old_string)
    if n == 0:
      return "<tool_use_error>String to replace not found in file.</tool_use_error>"
    if n > 1 and not replace_all:
      return (f"<tool_use_error>Found {n} matches of the string to replace. Add context to make "
              "it unique, or set replace_all to true.</tool_use_error>")
    new = text.replace(old_string, new_string) if replace_all else text.replace(old_string, new_string, 1)
    await self.s.write_file(p, new)
    self.read_state[p] = await self.mtime(p)
    line = text[:text.index(old_string)].count("\n") + 1
    start = max(1, line - 2)
    return (f"Edited {p} ({n if replace_all else 1} replacement). Around the edit:\n"
            + numbered(new, start, 5 + new_string.count("\n")).split("\n[...")[0])

  async def Glob(self, pattern, path=None):
    root = self.abs(path or self.cwd)
    code = ("import glob,os,sys\n"
            "r,p=sys.argv[1],sys.argv[2]\n"
            "m=[f for f in glob.glob(os.path.join(r,p),recursive=True) if os.path.isfile(f)]\n"
            "m.sort(key=lambda f:-os.path.getmtime(f))\n"
            f"print(len(m));print('\\n'.join(m[:{GLOB_LIMIT}]))")
    r = await self.sh(f"python3 -c {shlex.quote(code)} {shlex.quote(root)} {shlex.quote(pattern)}", 120)
    lines = r.get("output", "").splitlines()
    if not lines or not lines[0].isdigit():
      return f"<tool_use_error>{r.get('output', '')[:500]}</tool_use_error>"
    n, files = int(lines[0]), [l for l in lines[1:] if l.strip()]
    if not files:
      return "No files found"
    more = f"\n[{n - len(files)} more not shown; narrow the pattern]" if n > len(files) else ""
    return "\n".join(files) + more

  async def Grep(self, pattern, path=None, glob=None, output_mode="files_with_matches",
                 context=0, head_limit=GREP_LIMIT, **kw):
    root = shlex.quote(self.abs(path or self.cwd))
    mode = output_mode or "files_with_matches"
    flags = ["-i"] if kw.get("-i") else []
    q = shlex.quote(pattern)
    rg = ["rg", "--no-messages", "--hidden", "-g", "!.git"] + flags
    gr = ["grep", "-rEI", "--exclude-dir=.git"] + flags
    if glob:
      rg += ["-g", shlex.quote(glob)]
      gr += [f"--include={shlex.quote(glob)}"]
    if mode == "content":
      rg += ["-n"] + (["-C", str(int(context))] if context else [])
      gr += ["-n"] + (["-C", str(int(context))] if context else [])
    elif mode == "count":
      rg += ["-c"]
      gr += ["-c"]
    else:
      rg += ["-l"]
      gr += ["-l"]
    cmd = (f"if command -v rg >/dev/null; then {' '.join(rg)} -e {q} {root}; "
           f"else {' '.join(gr)} -e {q} {root}; fi")
    if mode == "count":
      cmd += " | grep -v ':0$'"
    r = await self.sh(cmd, 120)
    lines = [l for l in r.get("output", "").splitlines() if l.strip()]
    if not lines:
      return "No matches found"
    limit = int(head_limit or GREP_LIMIT)
    more = f"\n[{len(lines) - limit} more lines not shown]" if len(lines) > limit else ""
    return clip("\n".join(lines[:limit]) + more)

  async def TodoWrite(self, todos):
    clean = []
    for t in todos if isinstance(todos, list) else []:
      if isinstance(t, dict) and t.get("content"):
        status = t.get("status") if t.get("status") in ("pending", "in_progress", "completed") else "pending"
        clean.append({"content": str(t["content"]), "status": status,
                      "activeForm": str(t.get("activeForm") or t["content"])})
    self.todos = clean
    return ("Todos have been modified successfully. Keep using the todo list to track your "
            "progress, and proceed with the current task.")

  def todo_text(self):
    if not self.todos:
      return "(empty)"
    mark = {"pending": "[ ]", "in_progress": "[~]", "completed": "[x]"}
    return "\n".join(f"{n}. {mark[t['status']]} {t['content']}" for n, t in enumerate(self.todos, 1))

  async def run(self, name, args):
    """Runs one tool; every failure comes back as text for the model."""
    fn = getattr(self, name, None) if name in SCHEMAS else None
    if fn is None:
      return f"<tool_use_error>No such tool: {name}</tool_use_error>"
    try:
      return await fn(**args)
    except TypeError as exc:
      return f"<tool_use_error>Invalid arguments for {name}: {exc}</tool_use_error>"
    except (taskbridge.TaskError, KeyError, ValueError) as exc:
      return f"<tool_use_error>{type(exc).__name__}: {exc}</tool_use_error>"


def parse_args(fn):
  """Tool-call arguments as a dict, and the call rewritten as canonical JSON."""
  try:
    args = json.loads(fn.get("arguments") or "{}")
    if not isinstance(args, dict):
      raise TypeError("not a JSON object")
    fn["arguments"] = json.dumps(args, allow_nan=False)
    return args, None
  except (TypeError, ValueError) as exc:
    fn["arguments"] = "{}"
    return None, f"<tool_use_error>The arguments are not a JSON object ({exc}); send the call again.</tool_use_error>"


def scripts_text(limit=25):
  """The saved scripts, newest last, for the summary after a compaction."""
  return "\n".join(f"{p} (exit {e}): {t}" for p, t, e in SCRIPTS[-limit:])


def documents_text(exclude=(), limit=60):
  """Documents the agent opened, most used first, without the deliverable folders."""
  docs = [p for p in sorted(OPENED, key=lambda p: (-OPENED[p], p))
          if not any(p.startswith(d.rstrip("/") + "/") for d in exclude)]
  return "\n".join(f"- {p} (opened {OPENED[p]}x)" for p in docs[:limit])
