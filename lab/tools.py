"""Tool definitions and dispatch: every calculation tool sits behind the gate."""

import hashlib
import json
import os
import posixpath
import shlex

import taskbridge
from lab import cable_check as cable_mod
from lab import calc as calc_mod
from lab import load_combos as combos_mod
from lab import schedule as sched_mod
from lab import table_calc as tc
from lab.agent import tool
from lab.registry import EntryError, GateError

JSON_STR = "string"
# scratch space inside the task container (outside every deliverable path)
TASK_TMP = os.environ.get("LAB_TASK_TMP", "/tmp/lab")

DEFS = {
    "bash": tool("bash", "Run a bash command (120 s limit) and return its exit code and output.",
                 command="string"),
    "read_file": tool("read_file", "Read a text file.", path="string"),
    "write_file": tool("write_file", "Create or overwrite a file; parent folders are created.",
                       path="string", content="string"),
    "register_input": tool(
        "register_input",
        "Register one input in the register and run its checks (source, dimension, range, "
        "SI round trip, independent re-extraction, code edition). Returns status and every check. "
        "entry_json is a JSON object, one of:\n"
        'value: {"type":"value","id":"V_basic","quantity":"wind_speed","value":105,"unit":"mph",'
        '"description":"basic wind speed for Risk Category II","source":{"file":"<path>","page":12,'
        '"quote":"<exact text containing the number and the unit>"},'
        '"norm":{"name":"ASCE 7","edition":"2022","section":"26.5"}} (norm only for code values; '
        'unit "" for dimensionless factors).\n'
        'table: {"type":"table","id":"T1","title":"<exact table title>","source":{"file":..,"page":..},'
        '"columns":["Span","Shear"],"units":{"Span":"ft","Shear":"plf"},'
        '"column_quantities":{"Shear":"diaphragm_shear"},"key_column":"Span","rows":[[5,600],[6,520]],'
        '"lookup_rule":{"method":"exact|next_higher|next_lower|linear_interpolation",'
        '"source":{"file":..,"page":..,"quote":"<text that states how to read the table>"}}} '
        '(a column unit "@other_column" takes each row\'s unit from that column).\n'
        'schedule_input: {"type":"schedule_input","id":"S1","activities":[{"id":"A","name":"..",'
        '"duration":3,"unit":"day","duration_type":"working|calendar","source":{..}}],'
        '"dependencies":[{"pred":"A","succ":"B","type":"FS|SS|FF|SF","lag":0,"lag_unit":"day",'
        '"source":{..}}],"calendar":{"workdays":["Mon","Tue","Wed","Thu","Fri"],"holidays":["2027-01-01"],'
        '"source":{..}},"start_date":{"date":"2027-03-01","source":{..}}}.\n'
        "Quantities: " + ", ".join(sorted(__import__("lab.units", fromlist=["QUANTITIES"]).QUANTITIES)),
        entry_json=JSON_STR),
    "check_input": tool("check_input", "Status and checks of a register entry; recheck=true runs "
                        "the checks again (e.g. after the source text was corrected).",
                        id="string", recheck="boolean"),
    "get_input": tool("get_input", "A register entry with its value, unit, SI value and status. "
                      "Use id \"*\" for a summary of all entries.", id="string"),
    "calc": tool(
        "calc",
        "Evaluate an arithmetic expression with units (pint). variables_json maps names in the "
        'expression to register ids of verified values, e.g. {"q":"q_wind","L":"L_roof"}. '
        "Numbers without units are allowed; unit literals are not (register them). Allowed: "
        "+ - * / ** %, sqrt exp log log10 sin cos tan asin acos atan atan2 abs min max ceil floor, "
        "pi, x.to('kN/m'). result_unit converts the result ('' to keep). quantity checks its "
        "dimension ('' to skip). store_as saves the result as a verified derived value ('' not to).",
        expression="string", variables_json="string", result_unit="string", quantity="string",
        store_as="string"),
    "table_calc": tool(
        "table_calc",
        "Operations on registered tables. operation and args_json:\n"
        'lookup: {"table":"T1","key_column":"Span","key":"<register id>","target_column":"Shear",'
        '"store_as":"","quantity":""} applies the registered lookup rule; out-of-range keys are '
        "an error (no extrapolation). A literal key (not a register id) is accepted only for the "
        "exact rule.\n"
        'compute: {"table":"T1","expressions":{"cost":"qty * unit_price"},'
        '"aggregates":{"total":"sum(cost)"},"variables":{"rate":"<register id>"},"store_as":"T1c"} '
        "column names become identifiers (non-alphanumerics -> _); aggregates sum/mean/min/max/count "
        "need compatible dimensions. The result is a new derived table.\n"
        'export: {"table":"T1c","path":"<path>","format":"csv|xlsx","formula_comments":true}',
        operation="string", args_json="string"),
    "schedule": tool(
        "schedule",
        "Critical path schedule from a verified schedule_input entry: early/late dates, total and "
        "free float, critical path, project end; error on dependency cycles. options_json: "
        '{"start_date":"","end_date":"","export":{"path":"","format":"csv|xlsx"},"gantt_png":""} '
        "(gantt_png only when the task asks for a chart).",
        schedule_input_id="string", options_json="string"),
    "cable_check": tool(
        "cable_check",
        "Per circuit: ampacity from registered tables times correction factors, utilization, "
        "voltage drop and cumulative drop along the path from the source, pass/fail. spec_json: "
        '{"vd_limit":"<register id, e.g. 3 percent>","circuits":[{"id":"F1","parent":null,'
        '"current":"<id>","length":"<id>","voltage":"<id, line-to-line for 3 phases>","phases":3,'
        '"conductor":"4/0","sets":1,"ampacity":{"table":"<id>","key_column":"..","target_column":".."},'
        '"factors":[{"table":"<id>","key_column":"..","key":"<id or literal>","target_column":".."}],'
        '"resistance":{"table":"<id>","key_column":"..","target_column":"<ohm per length column>"}}]}',
        spec_json="string"),
    "load_combos": tool(
        "load_combos",
        "Load combinations from registered load effects and factors; returns the governing "
        'combination per effect. spec_json: {"cases":{"D":{"M":"<id>","V":"<id>"},"W":{...}},'
        '"combinations":[{"name":"1.2D+1.0W","factors":{"D":"<id>","W":"<id>"}}]} '
        "(every case in a combination needs every effect; register zeros explicitly).",
        spec_json="string"),
}

READ_ONLY = ("bash", "read_file")
INTEGRATOR_TOOLS = ("bash", "read_file", "write_file", "get_input", "check_input", "calc",
                    "table_calc", "schedule", "cable_check", "load_combos")


def defs(names):
  return [DEFS[n] for n in names]


def _json(text, what):
  if isinstance(text, (dict, list)):
    return text
  try:
    return json.loads(text or "{}")
  except ValueError as exc:
    raise EntryError(f"{what} is not valid JSON: {exc}") from exc


def _dump(obj):
  return json.dumps(obj, indent=1, default=str, ensure_ascii=False)


TEXT_SCRIPT = r'''
import sys, pathlib
src, page, out = sys.argv[1], sys.argv[2], sys.argv[3]
p = pathlib.Path(src); ext = p.suffix.lower(); text = None
if ext == ".pdf":
    import subprocess, shutil
    if shutil.which("pdftotext"):
        args = ["pdftotext", "-layout"] + (["-f", page, "-l", page] if page else []) + [src, out]
        if subprocess.run(args).returncode == 0:
            sys.exit(0)
    try:
        import pdfplumber
        with pdfplumber.open(src) as pdf:
            pages = [pdf.pages[int(page) - 1]] if page else pdf.pages
            text = "\n".join((pg.extract_text() or "") for pg in pages)
    except Exception as exc:
        text = None
elif ext in (".xlsx", ".xlsm"):
    import openpyxl
    wb = openpyxl.load_workbook(src, data_only=True)
    lines = []
    for ws in wb.worksheets:
        lines.append(f"# sheet {ws.title}")
        for row in ws.iter_rows(values_only=True):
            if any(v is not None for v in row):
                lines.append("\t".join("" if v is None else str(v) for v in row))
    text = "\n".join(lines)
elif ext == ".docx":
    import docx
    d = docx.Document(src)
    lines = [para.text for para in d.paragraphs]
    for t in d.tables:
        for r in t.rows:
            lines.append("\t".join(c.text for c in r.cells))
    text = "\n".join(lines)
else:
    text = p.read_bytes().decode("utf-8", "replace")
if text is None:
    sys.exit(3)
pathlib.Path(out).write_text(text)
'''


class TaskReader:
  """Text of project files in the task container (PDF via pdftotext/pdfplumber)."""

  def __init__(self, lab):
    self.lab = lab

  async def text(self, file, page=None):
    s = self.lab.session
    path = file if file.startswith("/") else posixpath.join(s.workdir, file)
    key = hashlib.sha1(f"{path}|{page}".encode()).hexdigest()[:16]
    out = f"{TASK_TMP}/text/{key}.txt"
    await s.write_file(f"{TASK_TMP}/text/extract.py", TEXT_SCRIPT)
    r = await s.exec(
        f"test -f {out} || python3 {TASK_TMP}/text/extract.py {shlex.quote(path)} "
        f"{shlex.quote(str(page or ''))} {out}", timeout_sec=300)
    if r.get("exit_code") != 0:
      return None
    return (await s.read_file(out)).decode("utf-8", "replace")


class Toolbox:
  """Dispatch for one agent: role, allowed tools, writable root."""

  def __init__(self, lab, names, write_root=None):
    self.lab = lab
    self.names = tuple(names)
    self.write_root = write_root  # None: anywhere; path: only below it

  @property
  def tools(self):
    return defs(self.names)

  def _allowed_path(self, path):
    if self.write_root is None:
      return True
    s = self.lab.session
    full = posixpath.normpath(path if path.startswith("/") else posixpath.join(s.workdir, path))
    return full == self.write_root or full.startswith(self.write_root.rstrip("/") + "/")

  async def _writer(self, path, data):
    if not self._allowed_path(path):
      self.lab.tracer.emit("gate_reject", None, reason="write outside the experiment directory",
                           path=path, allowed=self.write_root)
      raise GateError(f"refused: this role may only write below {self.write_root}", [path])
    await self.lab.session.write_file(path, data)

  async def __call__(self, name, args):
    tr = self.lab.tracer
    if name not in self.names:
      return f"error: there is no tool named {name}"
    try:
      out = await self._run(name, args)
      tr.emit("tool_call", None, tool=name, ok=True)
      return out
    except GateError as exc:  # traced as gate_reject by the register
      tr.emit("tool_call", None, tool=name, ok=False, error="gate")
      return f"refused: {exc}"
    except (tc.LookupOutOfRange, tc.IncompatibleAggregation, sched_mod.ScheduleError,
            calc_mod.CalcError) as exc:
      tr.emit("error", getattr(exc, "category", "calc_error"), tool=name, error=str(exc)[:500])
      return f"error ({getattr(exc, 'category', 'calc_error')}): {exc}"
    except EntryError as exc:
      tr.emit("error", None, tool=name, error=str(exc)[:500])
      return f"error: {exc}"
    except (taskbridge.TaskError, KeyError, TypeError, ValueError) as exc:
      tr.emit("error", "calc_error" if name not in ("bash", "read_file", "write_file") else None,
              tool=name, error=f"{type(exc).__name__}: {exc}"[:500])
      return f"error: {type(exc).__name__}: {exc}"

  async def _run(self, name, a):
    lab, reg = self.lab, self.lab.registry
    if name == "bash":
      r = await lab.session.exec(a["command"])
      return f"exit code {r['exit_code']}\n{r['output']}"
    if name == "read_file":
      return (await lab.session.read_file(a["path"])).decode("utf-8", "replace")
    if name == "write_file":
      await self._writer(a["path"], a["content"])
      return f"wrote {len(a['content'].encode())} bytes to {a['path']}"
    if name == "register_input":
      e = await reg.register(_json(a["entry_json"], "entry_json"))
      return _dump({"id": e["id"], "status": e["status"], "checks": e["checks"],
                    **({"si_value": e["si_value"], "si_unit": e.get("si_unit")} if "si_value" in e else {}),
                    **({"verified_cells": e.get("verified_cells")} if e["type"] == "table" else {})})
    if name == "check_input":
      e = await reg.recheck(a["id"]) if a.get("recheck") else reg.get(a["id"])
      return _dump({"id": e["id"], "status": e["status"], "checks": e["checks"]})
    if name == "get_input":
      if a["id"] == "*":
        return _dump(reg.summary())
      return _dump(reg.get(a["id"]))
    if name == "calc":
      return _dump(calc_mod.calc(reg, a["expression"], _json(a.get("variables_json"), "variables_json"),
                                 a.get("result_unit", ""), a.get("quantity", ""), a.get("store_as", "")))
    if name == "table_calc":
      op, x = a["operation"], _json(a.get("args_json"), "args_json")
      if op == "lookup":
        return _dump(await tc.lookup(reg, x["table"], x["key_column"], x["key"], x["target_column"],
                                     x.get("store_as", ""), x.get("quantity", "")))
      if op == "compute":
        return _dump(await tc.compute(reg, x["table"], x.get("expressions"), x.get("aggregates"),
                                      x.get("variables"), x.get("store_as", "")))
      if op == "export":
        return _dump(await tc.export(reg, x["table"], x["path"], x.get("format", "csv"),
                                     self._writer, x.get("formula_comments", True)))
      return "error: operation must be lookup, compute or export"
    if name == "schedule":
      o = _json(a.get("options_json"), "options_json")
      res = sched_mod.schedule(reg, a["schedule_input_id"], o.get("start_date") or None,
                               o.get("end_date") or None)
      exp = o.get("export") or {}
      if exp.get("path"):
        tid = f"{a['schedule_input_id']}__schedule"
        reg.add_derived(sched_mod.as_table(res, tid))
        res["exported"] = await tc.export(reg, tid, exp["path"], exp.get("format", "csv"), self._writer)
      if o.get("gantt_png"):
        await self._writer(o["gantt_png"], sched_mod.gantt_png(res))
        res["gantt_png"] = o["gantt_png"]
      return _dump(res)
    if name == "cable_check":
      return _dump(await cable_mod.cable_check(reg, _json(a["spec_json"], "spec_json")))
    if name == "load_combos":
      return _dump(combos_mod.load_combos(reg, _json(a["spec_json"], "spec_json")))
    return f"error: there is no tool named {name}"
