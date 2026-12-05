"""Read rules for the researcher: work from summaries.md, open files only on purpose.

- No folder listings of the project (find, tree, ls, du, os.walk, glob, ...):
  summaries.md already lists every file. Listing the research dir, the output
  folder or paths outside the project is fine.
- A project file (one that existed at the start) may be opened (read_file, or a
  bash command naming it) only after this iteration's decisions name it, with a
  reason. More files can be added with another write_decisions.
- No standalone Python scripts: code goes into calculations.md blocks, shared
  helpers into <rd>/lib/*.py.
Every check returns None (allowed) or the refusal text for the model.
"""

import os
import re

LISTING = re.compile(r"(?:^|[;&|(`\s])(?:find|tree|ls|du|locate)(?=\s|$|;|\|)"
                     r"|os\.walk|os\.listdir|os\.scandir|\bglob\.|\.rglob\(|\.glob\(|\.iterdir\(")
ABS_PATH = re.compile(r"(?<![\w.])(/[\w.\-/]*)")
REL_OUTPUT = re.compile(r"(?<![\w/.\-])(?:\./)?output(?=/|\b)")
PY_RUN = re.compile(r"\bpython[\d.]*\s+(?:-[A-Za-z]+\s+)*(?:-m\s+([\w.]+)|(['\"]?[\w./\-]+\.py)\b)")
RUNNABLE = ("calc_runner.py", "extract.py")  # the loop's own tools in the research folder
PY_WRITE = re.compile(r"(?:>>?|\btee(?:\s+-a)?)\s*['\"]?([\w./\-]+\.py)\b")

LISTING_REFUSED = """error: refused: no folder listings of the project. summaries.md lists \
every project file with its path and a summary (read_summaries). Open a single file your \
decisions name instead. Listing {rd} or the output folder is allowed."""

FILE_REFUSED = """error: refused: {names} not named in this iteration's decisions. Check its \
summary first (read_summaries); if you need the full file, add it with write_decisions \
(file + what you need from it), then open it."""

RUN_REFUSED = """error: refused: Python files are not run directly. Put the code into a \
calculations.md block and run it with run_calculations (its result is saved and reused); lib/*.py \
only holds helpers that blocks import. python3 -c for a quick look is fine."""

PY_REFUSED = """error: refused: no standalone scripts. Code goes into calculations.md blocks \
(run with run_calculations, results cached per block); shared helpers go into {rd}/lib/*.py \
and are imported by the blocks."""


def under(path, root):
  path, root = os.path.normpath(path), os.path.normpath(root)
  return path == root or path.startswith(root.rstrip("/") + "/")


class Access:
  def __init__(self, workdir, rd, project_files, allowed_dirs=()):
    self.workdir = os.path.normpath(workdir)
    self.rd = os.path.normpath(rd)
    self.files = set(project_files)
    self.by_name = {}
    for p in self.files:
      self.by_name.setdefault(os.path.basename(p), set()).add(p)
    self.allowed = [self.rd, os.path.join(self.workdir, "output"), "/tmp"]
    self.allowed += [os.path.normpath(d) for d in allowed_dirs if d]
    self.decisions = ""

  def new_iteration(self):
    self.decisions = ""

  def decide(self, text):
    self.decisions += "\n" + (text or "")

  # -- folder listings --------------------------------------------------------
  def listing(self, command):
    """Refusal text if `command` lists project folders."""
    if not LISTING.search(command):
      return None
    paths = ABS_PATH.findall(command)
    if REL_OUTPUT.search(command):
      paths.append(os.path.join(self.workdir, "output"))
    if not paths:  # bash starts in the project folder
      return LISTING_REFUSED.format(rd=self.rd)
    for p in paths:
      p = os.path.normpath(p)
      in_project = under(p, self.workdir) or under(self.workdir, p)
      if in_project and not any(under(p, a) for a in self.allowed):
        return LISTING_REFUSED.format(rd=self.rd)
    return None

  # -- project files ------------------------------------------------------------
  def named(self, text):
    """Project files that `text` names, by full path or by file name."""
    out = {p for p in self.files if p in text}
    for name, paths in self.by_name.items():
      if re.search(r"(?<![\w.\-])" + re.escape(name) + r"(?![\w\-])", text):
        out |= paths
    return out

  def unapproved(self, text):
    approved = self.named(self.decisions)
    return sorted(self.named(text) - approved)

  def read(self, path):
    p = path if path.startswith("/") else os.path.join(self.workdir, path)
    p = os.path.normpath(p)
    if p in self.files and p not in self.named(self.decisions):
      return FILE_REFUSED.format(names=os.path.basename(p))
    return None

  def bash(self, command):
    refused = self.listing(command)
    if refused:
      return refused
    refused = self.run_script(command)
    if refused:
      return refused
    m = PY_WRITE.search(command)
    if m and self.script(m.group(1)):
      return self.script(m.group(1))
    names = self.unapproved(command)
    if names:
      return FILE_REFUSED.format(names=", ".join(os.path.basename(n) for n in names[:5]))
    return None

  # -- scripts --------------------------------------------------------------------
  def script(self, path):
    """Refusal text for writing a .py file outside <rd>/lib."""
    if not path.endswith(".py"):
      return None
    p = os.path.normpath(path if path.startswith("/") else os.path.join(self.workdir, path))
    if under(p, os.path.join(self.rd, "lib")):
      return None
    return PY_REFUSED.format(rd=self.rd)

  def run_script(self, command):
    """Refusal text for running a .py file or module other than the loop's own tools."""
    for m in PY_RUN.finditer(command):
      if m.group(1):  # python -m module: only standard tools (pip, json.tool, ...)
        if m.group(1).split(".")[0] not in ("pip", "json", "zipfile", "py_compile", "pytest"):
          return RUN_REFUSED
        continue
      path = m.group(2).strip("'\"")
      if os.path.basename(path) in RUNNABLE and (not path.startswith("/") or under(path, self.rd)):
        continue
      return RUN_REFUSED
    return None
