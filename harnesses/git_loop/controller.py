"""The git loop controller: Spec -> Eval -> Loop -> Refine, with main as the ratchet.

Per iteration: the Critic (if on) adds attacks to main; each Worker gets a
worktree of main and may write only solution/; the controller commits, checks
integrity (`git diff --quiet <eval tag> HEAD -- task.md spec.md eval.py` and
only solution/ changed), runs the candidate and main in the task container,
scores both, and fast-forwards main to the best candidate if its score tuple
is higher. Every other candidate is kept under refs/attempts/<n>.

Write permissions are enforced here, not by the prompts: ws_write checks the
path against the role's prefixes, and the integrity check rejects any
candidate that changed something else.
"""

import asyncio
import hashlib
import json
import math
import posixpath
import secrets
import time

from . import config as config_mod
from . import calctools, gitws, llm, prompts, score as score_mod, specbook
from .metrics import Ledger, Metrics
from .taskbox import TaskBox, deliverables_from_instruction, parse_deliverables

FROZEN = ("task.md", "spec.md", "spec.json", "eval.py")
WRITE_RULES = {
    "spec": (),          # spec items only through spec_add (ranked, saved at once)
    "eval": (),          # checks only through add_check; eval.py is generated
    "worker": ("solution/",),
    "refiner": ("solution/",),
    "critic": ("attacks/",),
    "spec_review": (),
    "judge": (),
}
RESULTS_HEADER = ("iteration\tlabel\tcommit\tgate\tagreement\tsurvived\tjudge\tchecks\tprogress\tdecision"
                  "\tcost_usd\telapsed_s\n")
FINAL_RESERVE_SEC = 300  # kept free for evaluating, publishing and the bundle

CALC_TOOLS = [
    llm.tool("calc_table", "Compute a table with units. table: CSV whose header cells are 'name' or "
             "'name [unit]' (e.g. 'span [m]'); formulas: one 'out [unit] = expression' per line, "
             "evaluated per row with units carried through (a unit mismatch is an error, not a wrong "
             "number); save_as: '' or a writable path for the result as CSV.",
             table="string", formulas="string", save_as="string"),
    llm.tool("unit_check", "Convert a value with its unit and show its SI base form, dimension and "
             "physical quantity. value: e.g. '12.5 MW'; to: a unit, a quantity name (pressure, "
             "line_load, power, ...) or ''.", value="string", to="string"),
    llm.tool("unit_equation", "Check equations by their units only (no numbers needed): derives the "
             "unit of each result, simplifies it to SI, shows the symbolic form and compares it with "
             "the expected unit or physical quantity, including the scale factor (e.g. kN*m vs N*m). "
             "equations: 'name = expr' per line (^ or ** for powers; sqrt, exp, log, sin, ...); units: "
             "'name = unit' per input, separated by ';' or lines; expected: unit or quantity name.",
             equations="string", units="string", expected="string"),
    llm.tool("plausibility", "Run equations on a happy path (typical values) and edge cases (each input "
             "at its min and max, all min, all max); shows sensitivities and flags results outside the "
             "plausible range and likely unit slips (factor 1000, 3.6, 9.81, ...). inputs: "
             "'name = typical | min | max' per line, each with its unit, or 'name = value' for a "
             "constant; expected: unit or quantity, optionally with a range, e.g. 'kN/m [0.5 .. 200]'; "
             "claimed: '' or the value your solution computed for the typical inputs, e.g. '562 Pa'.",
             equations="string", inputs="string", expected="string", claimed="string"),
]
CALC_NAMES = {t["function"]["name"] for t in CALC_TOOLS}


def allowed(rule, rel):
  rel = posixpath.normpath(rel.strip()) if rel and rel.strip() else ""
  if not rel or rel == "." or rel.startswith(("..", "/", ".git")) or ".git" in rel.split("/"):
    return None
  for p in WRITE_RULES[rule]:
    if rel == p or (p.endswith("/") and rel.startswith(p)):
      return rel
  return None


class State:
  """A workspace state evaluated in the task container."""

  def __init__(self, label, sha, tree=None):
    self.label, self.sha, self.tree = label, sha, tree
    self.score = score_mod.Score()
    self.valid, self.reason = True, ""
    self.run = self.eval = None
    self.attacks, self.judge_reasons = {}, ""
    self.values = {}


class GitLoop:
  def __init__(self, session, cfg=None, env=None):
    import os
    self.s = session
    self.env = os.environ if env is None else env
    self.cfg = cfg or config_mod.load(self.env)
    self.on = self.cfg["components"]
    self.model = self.env.get("MODEL_NAME", "")
    self.ledger = Ledger()
    left = session.time_left()
    self.task_deadline = math.inf if left is None else time.monotonic() + left
    self.t0 = time.monotonic()
    digest = hashlib.sha256(session.instruction.encode()).hexdigest()[:8]
    self.run_id = f"{time.strftime('%Y%m%d-%H%M%S')}-{digest}-{secrets.token_hex(2)}"
    self.ws = gitws.Workspace(gitws.default_root(self.env), self.run_id)
    self.metrics = Metrics(self.ws.base / "metrics.jsonl")
    self.box = TaskBox(session, self.cfg, self.run_id)
    self.main = State("main0", None)
    self.main.score.gate = -1
    self.scheme = score_mod.Scheme(self.cfg)
    self.judge_cache = {}
    self.attempts = 0
    self.deliverables = []
    self.eval_tag = "eval/v1"
    self.published_sha = None
    self.book = specbook.SpecBook()
    self.progress = {}  # label -> {"calls": n, "wrote": bool} for the worker nudge
    self.plaus = {}     # label -> plausibility calls with a claimed value (for verification)

  # -- runtime interface for llm.run_agent -------------------------------------
  def model_for(self, role):
    return config_mod.model_for(self.cfg, role, self.model)

  def deadline_for(self, max_sec):
    return min(time.monotonic() + max_sec, self.task_deadline - FINAL_RESERVE_SEC)

  def over_budget(self, role=None):
    # the judge finishes its verdict: a round that started is scored completely (a judge cut
    # off by the budget answered empty in run 3 and vetoed both candidates)
    if role == "judge":
      return False
    return self.ledger.over(self.cfg["budget_usd"])

  @property
  def session(self):
    return self.s

  def time_left(self):
    return self.task_deadline - time.monotonic()

  def stop_reason(self):
    if self.time_left() < self.cfg["reserve_sec"]:
      return "time"
    if self.over_budget():
      return "budget"
    return None

  # -- tools ------------------------------------------------------------------
  def tools(self, role, tree, label=None, rule=None):
    """Tool list and executor for a role working on the folder `tree`."""
    rule = rule or role
    defs = [llm.tool("bash", "Run a bash command in the task container (120 s limit); "
                     "for inspecting the task's files.", command="string"),
            llm.tool("read_file", "Read a text file in the task container.", path="string"),
            llm.tool("ws_list", "List the files of your workspace."),
            llm.tool("ws_read", "Read a file of your workspace (path relative to it).", path="string")]
    if WRITE_RULES[rule]:
      defs.append(llm.tool("ws_write", "Create or overwrite a workspace file. Writable: "
                           + ", ".join(WRITE_RULES[rule]), path="string", content="string"))
    if role in ("worker", "refiner"):
      defs.append(llm.tool("run_candidate", "Run solution/run.py and eval.py on your current files "
                           "in the task container; returns the run output and the eval result."))
    if rule == "spec":
      defs.append(llm.tool("spec_add", "Add one spec item at its importance rank; saved at once. "
                           "importance: 1 (P1 required), 2 (P2 important), 3 (P3 nice to have); kind: "
                           + ", ".join(specbook.KINDS) + "; depends_on: ids of the items it builds on "
                           "(e.g. '3, 5'), or ''. Every item it depends on is raised to at least its "
                           "importance.", importance="integer", kind="string", text="string",
                           depends_on="string"))
      defs.append(llm.tool("spec_rank", "Change the importance of item `id` (1, 2 or 3). An item "
                           "stays at least as important as every item that depends on it.",
                           id="integer", importance="integer"))
      defs.append(llm.tool("spec_link", "Declare that item `id` depends on the items in depends_on "
                           "(e.g. '2, 4'); those are raised to at least its importance.",
                           id="integer", depends_on="string"))
    if rule == "eval":
      defs.append(llm.tool("add_check", "Add one check script (Python source) for spec item `item` "
                           "(its id #n in spec.md); the check takes that item's importance. Saved at "
                           "once. Exit 0 = requirement holds.", item="integer", name="string",
                           code="string"))
      defs.append(llm.tool("try_eval", "Run eval.py against an empty output folder."))
    if self.on["calc_tools"] and role in self.cfg["calc_tools_roles"]:
      defs += CALC_TOOLS

    async def execute(name, args):
      self.metrics.emit("tool", role=role, name=name, label=label)
      result = await run(name, args)
      return result + self.nudge(rule, label, name, args, result)

    async def run(name, args):
      if name == "bash":
        r = await self.box.sh(args.get("command", ""), 120)
        return f"exit code {r.get('exit_code')}\n{r.get('output', '')}"
      if name == "read_file":
        try:
          return (await self.s.read_file(args.get("path", ""))).decode("utf-8", "replace")
        except Exception as exc:  # taskbridge.TaskError and friends
          return f"error: {exc}"
      if name == "ws_list":
        return "\n".join(sorted(p.relative_to(tree).as_posix() for p in tree.rglob("*")
                                if p.is_file() and ".git" not in p.relative_to(tree).parts))
      if name == "ws_read":
        rel = posixpath.normpath(str(args.get("path", "")).strip() or ".")
        p = tree / rel
        if rel.startswith(("..", "/")) or ".git" in rel.split("/") or not p.is_file():
          return f"error: no file {args.get('path')!r} in the workspace"
        return p.read_text(errors="replace")
      if name == "ws_write":
        rel = allowed(rule, args.get("path", ""))
        if rel is None:
          self.metrics.emit("permission_denied", role=role, path=args.get("path"), label=label)
          return f"error: {role} may write only {', '.join(WRITE_RULES[rule]) or 'nothing'}"
        p = tree / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(str(args.get("content", "")))
        return f"wrote {p.stat().st_size} bytes to {rel}"
      if name in CALC_NAMES and self.on["calc_tools"] and role in self.cfg["calc_tools_roles"]:
        return await self.calc(name, args, rule, tree, label)
      if name == "run_candidate" and role in ("worker", "refiner"):
        return await self.try_candidate(label, tree)
      if name == "spec_add" and rule == "spec":
        pos, item = self.book.add(args.get("importance"), args.get("kind"), args.get("text"),
                                  depends_on=args.get("depends_on"))
        if pos is None:
          return f"error: {item}"
        self.save_spec()
        raised = item.pop("raised", [])
        self.metrics.emit("spec_item", importance=item["importance"], kind=item["kind"], rank=pos,
                          id=item["id"], depends_on=item["depends_on"], raised=raised)
        return (f"added #{item['id']} as item {pos} of {len(self.book.items)} "
                f"([P{item['importance']}] {item['kind']})" + self.raised_text(raised))
      if name in ("spec_rank", "spec_link") and rule == "spec":
        if name == "spec_rank":
          changed, note = self.book.rank(args.get("id"), args.get("importance"))
        else:
          changed, note = self.book.link(args.get("id"), args.get("depends_on"))
        if changed is None:
          return f"error: {note}"
        self.save_spec()
        it = self.book.get(int(args.get("id")))
        self.metrics.emit(name, id=it["id"], importance=it["importance"], depends_on=it["depends_on"],
                          raised=changed)
        return (f"#{it['id']} is now [P{it['importance']}] at position {self.book.position(it)}"
                + (f"; needs {it['depends_on']}" if it["depends_on"] else "")
                + (f" ({note})" if note else "") + self.raised_text(changed))
      if name == "add_check" and rule == "eval":
        code = str(args.get("code", ""))
        try:
          compile(code, "check", "exec")
        except SyntaxError as exc:
          return f"error: the check does not compile: {exc}"
        ids = specbook.parse_ids(args.get("item"))
        item = self.book.get(ids[0]) if ids else None
        if item is None:
          return ("error: name the spec item the check belongs to (item = its id #n); ids: "
                  + ", ".join(f"#{it['id']} {it['kind']}" for it in self.book.items))
        seq = len(list((tree / "tests").glob("check_P*.py"))) + 1
        rel = specbook.check_filename(item["importance"], seq, args.get("name"), item["id"])
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        (tree / rel).write_text(code)
        self.metrics.emit("check_added", file=rel, item=item["id"], importance=item["importance"])
        return f"saved {rel} (P{item['importance']}, for #{item['id']} {item['kind']})"
      if name == "try_eval" and rule == "eval":
        await self.box.sync("evalcheck", tree)
        ev = await self.box.run_eval("evalcheck")
        return json.dumps({"parsed": ev["ok"], "gate": ev["gate"], "output": ev["output"][-2500:]})
      return f"error: no tool named {name}"

    return defs, execute

  NUDGE_TEXT = {
      "worker": ("{calls} tool calls and no solution/ file written yet. Stop exploring: write a "
                 "complete first solution/run.py now from the spec, then run_candidate.",
                 "{since} tool calls since your last change or run. Apply what you found to "
                 "solution/ now and run_candidate; fix the highest-ranked failed check first."),
      "critic": ("{calls} tool calls and no attack written yet. Write attacks/{prefix}_1.py now for "
                 "the weakest point you have found.",
                 "{made} of {k} attacks written, {since} tool calls since the last one. Write the "
                 "next attack now."),
      "spec": ("{calls} tool calls and no spec item added yet. Add the deliverables and P1 "
               "requirements now with spec_add.",
               "{since} tool calls since your last spec_add. Add what you found now."),
      "eval": ("{calls} tool calls and no check added yet. Add the P1 checks now with add_check.",
               "{since} tool calls since your last add_check. Add what you found now."),
  }
  NUDGE_TEXT["refiner"] = NUDGE_TEXT["worker"]

  def start_progress(self, rule, label, max_turns, prefix=""):
    self.progress[(rule, label)] = {"calls": 0, "since": 0, "made": 0, "max_turns": max_turns,
                                    "prefix": prefix}

  def nudge(self, rule, label, name, args, result):
    """Appends a controller note to a tool result when a role explores without output.

    Output per role: Worker/Refiner a solution/ write or run_candidate; Critic an attack
    written; Spec a spec item; Eval a check. First nudge after `first` calls without any
    output, then again after `rolling` calls since the last output. The Critic is also
    nudged when its remaining turns are at most twice the attacks still missing.
    """
    if not self.on["nudge"] or rule not in self.cfg["nudge"]:
      return ""
    st = self.progress.setdefault((rule, label), {"calls": 0, "since": 0, "made": 0,
                                                  "max_turns": 0, "prefix": ""})
    st["calls"] += 1
    st["since"] += 1
    ok = not str(result).startswith("error")
    path = str(args.get("path", ""))
    produced = ok and (
        (rule in ("worker", "refiner") and (name == "run_candidate"
                                            or (name == "ws_write" and path.startswith("solution/"))))
        or (rule == "critic" and name == "ws_write" and path.startswith("attacks/"))
        or (rule == "spec" and name in ("spec_add", "spec_rank", "spec_link"))
        or (rule == "eval" and name == "add_check"))
    if produced:
      st["made"] += 1
      st["since"] = 0
      return ""
    first, rolling = self.cfg["nudge"][rule]
    k = self.cfg["critic_k"]
    first_text, rolling_text = self.NUDGE_TEXT[rule]
    text = None
    if st["made"] == 0 and st["calls"] >= first:
      text = first_text
    elif st["made"] > 0 and st["since"] >= rolling and (rule != "critic" or st["made"] < k):
      text = rolling_text
    if rule == "critic" and st["made"] < k and st["max_turns"]:
      left, missing = st["max_turns"] - st["calls"], k - st["made"]
      if left <= 2 * missing:
        text = (f"{left} turns left and {missing} of {k} attacks missing: write them now; simple, "
                "specific checks are fine.")
    if text is None:
      return ""
    self.metrics.emit("nudge", role=rule, label=label, calls=st["calls"], since=st["since"],
                      made=st["made"])
    return "\n[controller: " + text.format(calls=st["calls"], since=st["since"], made=st["made"],
                                            k=k, prefix=st["prefix"]) + "]"

  async def calc(self, name, args, rule, tree, label=None):
    """Runs a calctools function off the event loop, with a time limit."""
    a = {k: str(v) for k, v in args.items()}
    fn = {"unit_check": lambda: calctools.unit_check(a.get("value", ""), a.get("to", "")),
          "unit_equation": lambda: calctools.unit_equation(a.get("equations", ""), a.get("units", ""),
                                                           a.get("expected", "")),
          "plausibility": lambda: calctools.plausibility(a.get("equations", ""), a.get("inputs", ""),
                                                         a.get("expected", ""), a.get("claimed", "")),
          "calc_table": lambda: calctools.calc_table(a.get("table", ""), a.get("formulas", ""))}[name]
    try:
      out = await asyncio.wait_for(asyncio.to_thread(fn), self.cfg["calc_tool_timeout_sec"])
    except asyncio.TimeoutError:
      return f"error: {name} took longer than {self.cfg['calc_tool_timeout_sec']} s; simplify the input"
    flagged = isinstance(out, str) and ("MISMATCH" in out or "FLAGS:" in out or "INCOMPATIBLE" in out
                                        or "SCALE DIFFERS" in out)
    if name == "calc_table":
      out, csv_text = out
      flagged = "ERRORS:" in out
      save = a.get("save_as", "").strip()
      if save and csv_text:
        rel = allowed(rule, save)
        if rel is None:
          out += f"\n(not saved: {save} is outside {', '.join(WRITE_RULES[rule]) or 'your writable paths'})"
        else:
          p = tree / rel
          p.parent.mkdir(parents=True, exist_ok=True)
          p.write_text(csv_text)
          out += f"\nsaved {len(csv_text)} bytes to {rel}"
    error = str(out).startswith("error")
    if name == "plausibility" and not error and a.get("claimed", "").strip():
      self.plaus.setdefault(label, []).append(
          {"claimed": a["claimed"], "expected": a.get("expected", ""), "flagged": flagged})
    self.metrics.emit("calc_tool", name=name, flagged=flagged, error=error, label=label)
    return out

  @staticmethod
  def raised_text(changed):
    if not changed:
      return ""
    return "; raised by the dependency rule: " + ", ".join(
        f"#{i} P{a}->P{b}" for i, a, b in changed)

  async def rank_spec(self):
    """Rank rules: re-prompt the Spec role with the problems, then rank the list if still needed."""
    rules = self.cfg["spec_rules"]
    problems = self.book.problems(rules["max_p1_share"], rules["min_items"])
    for n in range(rules["rounds"]):
      if not problems:
        break
      self.metrics.emit("spec_rank_problems", round=n + 1, problems=problems)
      await self.agent("spec", prompts.SPEC, self.task_md() + "\n# Current spec.md\n"
                       + (self.ws.path / "spec.md").read_text() + "\n"
                       + prompts.SPEC_RANK.format(problems="\n".join(f"- {p}" for p in problems)),
                       self.ws.path, label=f"rank{n + 1}")
      problems = self.book.problems(rules["max_p1_share"], rules["min_items"])
    forced = []
    if problems and rules["force"]:
      forced = self.book.force_rank(rules["max_p1_share"])
      self.save_spec()
      self.metrics.emit("spec_rank_forced", demoted=forced, problems=problems,
                        left=self.book.problems(rules["max_p1_share"], rules["min_items"]))
    return problems, forced

  async def add_value_checks(self):
    """One more Eval round for value items that have no check yet."""
    for n in range(self.cfg["eval_value_rounds"]):
      have = {specbook.check_item(p.name) for p in (self.ws.path / "tests").glob("check_P*.py")}
      missing = [it for it in self.book.items if it["kind"] == "value" and it["id"] not in have]
      if not missing:
        return []
      self.metrics.emit("eval_missing_values", round=n + 1, items=[it["id"] for it in missing])
      await self.agent("spec", prompts.EVAL, self.task_md() + "\n# spec.md\n"
                       + (self.ws.path / "spec.md").read_text() + "\n" + prompts.EVAL_MISSING.format(
                           items="\n".join(f"- #{it['id']} {it['text']}" for it in missing)),
                       self.ws.path, label=f"evalvalues{n + 1}", rule="eval")
    have = {specbook.check_item(p.name) for p in (self.ws.path / "tests").glob("check_P*.py")}
    return [it["id"] for it in self.book.items if it["kind"] == "value" and it["id"] not in have]

  def save_spec(self):
    self.book.save(self.ws.path / "spec.json", self.ws.path / "spec.md")

  def verification(self, label, checks):
    """Per value item: verified (a clean plausibility call claimed its reported value), flagged
    (only flagged calls matched), unchecked, or no value (no check reported one)."""
    if not (self.on["calc_tools"] and self.on["verify_values"]):
      return [], None
    got = specbook.item_values(checks)
    calls, tol = self.plaus.get(label, []), self.cfg["verify_rtol"]
    rows = []
    for it in self.book.items:
      if it["kind"] != "value":
        continue
      vals = got.get(it["id"], {})
      status = "no value"
      for name, num in vals.items():
        hits = [c for c in calls if calctools.claimed_matches(c["claimed"], c["expected"], num, tol)]
        st = ("verified" if any(not c["flagged"] for c in hits) else "flagged" if hits else "unchecked")
        status = st if status == "no value" or st == "unchecked" else status
      rows.append({"id": it["id"], "text": it["text"][:80], "values": vals, "status": status})
    share = (sum(r["status"] == "verified" for r in rows) / len(rows)) if rows else None
    return rows, share

  def verification_text(self, rows):
    todo = [r for r in rows if r["status"] != "verified"]
    if not todo:
      return "\nvalue items: all verified with plausibility." if rows else ""
    lines = []
    for r in todo:
      v = ", ".join(f"{k} = {n:g}" for k, n in r["values"].items()) or "no VALUE reported by its check"
      lines.append(f"- #{r['id']} {r['text']} ({v}): {r['status']}")
    return ("\n\nNot yet verified (call plausibility with your equations, typical/min/max inputs and "
            "claimed = the value with its unit; a flagged result needs a fix):\n" + "\n".join(lines))

  async def try_candidate(self, label, tree):
    lbl = f"{label}-try"
    await self.box.sync(lbl, tree)
    run = await self.box.run_solution(lbl)
    ev = await self.box.run_eval(lbl)
    failed = [c for c in ev["checks"] if not c.get("ok")]
    partial = self.scheme.weighted
    rows, verified = self.verification(label, ev["checks"])
    self.metrics.emit("try", label=label, run_exit=run["exit_code"], gate=ev["gate"],
                      checks=round(score_mod.checks_passed(ev["checks"], partial), 4),
                      p1=round(score_mod.checks_passed(ev["checks"], partial, importance=1), 4),
                      n_checks=len(ev["checks"]), n_failed=len(failed), verified=verified,
                      value_status={r["id"]: r["status"] for r in rows})
    return (f"run.py exit code {run['exit_code']}\n{run['output'][-3000:]}\n\n"
            f"eval: parsed={ev['ok']} gate={ev['gate']}\nfailed checks: "
            f"{json.dumps(failed)[:3000]}\nvalues: {json.dumps(ev['values'])[:1500]}"
            + ("" if ev["ok"] else f"\neval output: {ev['output'][-1500:]}")
            + self.verification_text(rows))

  async def agent(self, role, system, user, tree, label=None, rule=None, max_sec=None, max_turns=None):
    defs, execute = self.tools(role, tree, label, rule)
    big = role in ("worker", "refiner")
    t0 = time.monotonic()
    turns = max_turns or (self.cfg["worker_max_turns"] if big else self.cfg["role_max_turns"])
    self.start_progress(rule or role, label, turns, prefix=label or "")
    text = await llm.run_agent(
        self, role, system.format(workdir=self.s.workdir, outputs_dir="", k="", prefix=""),
        user, defs, execute, turns,
        max_sec or (self.cfg["worker_max_sec"] if big else self.cfg["role_max_sec"]))
    self.metrics.emit("role_end", role=role, label=label, seconds=round(time.monotonic() - t0, 1),
                      reply=(text or "")[:500])
    return text or ""

  # -- phases -------------------------------------------------------------------
  def task_md(self):
    return f"# Task\n\nWorking folder: {self.s.workdir}\n\n{self.s.instruction}\n"

  async def phase_spec(self):
    """Minimal spec first (deliverables named in the task), then ranked items added one by one."""
    self.metrics.context["phase"] = "spec"
    for d in deliverables_from_instruction(self.s.instruction, self.s.workdir):
      self.book.add(1, "deliverable", f"{d} (named in the task)", source="controller")
    self.save_spec()
    if self.on["spec"]:
      await self.agent("spec", prompts.SPEC, self.task_md() + "\n# Current spec.md\n"
                       + (self.ws.path / "spec.md").read_text() + "\nAdd the spec items.", self.ws.path)
      if self.on["spec_review"]:
        review = await self.agent("spec_review", prompts.SPEC_REVIEW, self.task_md() + "\n# spec.md\n"
                                  + (self.ws.path / "spec.md").read_text(), self.ws.path)
        approved = review.strip("*_. \n").upper().startswith("APPROVE")
        self.metrics.emit("spec_review", approved=approved, issues=review[:1500])
        if not approved and review.strip():
          await self.agent("spec", prompts.SPEC, self.task_md() + "\n# Current spec.md\n"
                           + (self.ws.path / "spec.md").read_text() + "\n"
                           + prompts.SPEC_REVISE.format(issues=review), self.ws.path)
    problems, forced = await self.rank_spec() if self.on["spec"] else ([], [])
    self.deliverables = self.book.deliverables()
    if not self.deliverables:
      self.metrics.emit("spec_fallback", reason="no deliverable path found")
    self.ws.commit(self.ws.path, "spec")
    self.metrics.emit("phase_end", deliverables=self.deliverables, items=len(self.book.items),
                      by_importance={f"P{i}": sum(it["importance"] == i for it in self.book.items)
                                     for i in (1, 2, 3)},
                      by_kind={k: sum(it["kind"] == k for it in self.book.items) for k in specbook.KINDS},
                      links=sum(len(it["depends_on"]) for it in self.book.items),
                      p1_tops=self.book.p1_tops(), rank_problems=problems, forced=forced)

  async def phase_eval(self):
    """eval.py is generated; the Spec role adds ranked check scripts to tests/ one by one."""
    self.metrics.context["phase"] = "eval"
    (self.ws.path / "eval.py").write_text(specbook.render_eval(self.deliverables))
    if self.on["llm_eval"]:
      await self.agent("spec", prompts.EVAL, self.task_md() + "\n# spec.md\n"
                       + (self.ws.path / "spec.md").read_text() + "\nAdd the checks.",
                       self.ws.path, label="eval", rule="eval")
      unchecked = await self.add_value_checks()
    else:
      unchecked = []
    await self.box.sync("evalcheck", self.ws.path)
    ev = await self.box.run_eval("evalcheck")
    if not ev["ok"] or ev["gate"]:
      self.metrics.emit("error", error=f"generated eval.py on an empty folder: parsed={ev['ok']} "
                        f"gate={ev['gate']} {ev['output'][-500:]}")
    self.ws.commit(self.ws.path, "eval")
    self.ws.tag(self.eval_tag)
    checks = sorted(p.name for p in (self.ws.path / "tests").glob("check_P*.py"))
    self.metrics.emit("phase_end", eval_tag=self.eval_tag, checks=checks,
                      by_importance={f"P{i}": sum(c.startswith(f"check_P{i}") for c in checks)
                                     for i in (1, 2, 3)}, values_without_check=unchecked)

  # -- evaluation ---------------------------------------------------------------
  async def evaluate(self, st, rerun=True):
    """Runs a state in the task container and fills st.run, st.eval, st.attacks."""
    if rerun:
      await self.box.sync(st.label, st.tree)
      st.run = await self.box.run_solution(st.label)
      st.eval = await self.box.run_eval(st.label)
      st.values = st.eval["values"] if st.eval["gate"] else {}
    if self.on["critic"]:
      await self.sync_attacks(st.label)
      st.attacks = await self.box.run_attacks(st.label)
    st.score.gate = int(st.eval["gate"]) if st.eval else 0
    st.score.checks = (score_mod.checks_passed(st.eval["checks"], self.scheme.weighted)
                       if st.eval and self.on["checks_tiebreak"] else 0.0)
    st.score.survived = score_mod.survived({k: v["survived"] for k, v in st.attacks.items()})
    if self.on["judge"] and st.score.gate == 1:
      if st.sha not in self.judge_cache:
        self.judge_cache[st.sha] = await self.judge(st)
      judged, st.judge_reasons = self.judge_cache[st.sha]
      st.score.judge = judged if judged is not None else 0.0
      if judged is not None and judged < self.cfg["judge_veto"]:
        # e.g. placeholder files that pass the built-in checks: not accepted as passing
        st.score.gate = 0
        st.reason = f"judge veto ({st.score.judge:g} < {self.cfg['judge_veto']:g})"
        self.metrics.emit("judge_veto", label=st.label, judge=st.score.judge,
                          reasons=st.judge_reasons[:300])
    else:
      st.score.judge = 0.0

  async def sync_attacks(self, label):
    d = self.box.dir(label)
    await self.box.sh(f"rm -rf {d}/attacks && mkdir -p {d}/attacks", 60)
    for p in sorted((self.ws.path / "attacks").glob("*.py")):
      await self.s.write_file(f"{d}/attacks/{p.name}", p.read_bytes())

  async def judge(self, st):
    system = prompts.JUDGE.replace("{outputs_dir}", self.box.dir(st.label) + "/out")
    spec = (self.ws.path / "spec.md").read_text()
    text = await self.agent("judge", system, self.task_md() + "\n# spec.md\n" + spec,
                            self.ws.path, label=st.label)
    try:
      obj = json.loads(text[text.index("{"): text.rindex("}") + 1])
      crit = obj.get("criteria") if isinstance(obj.get("criteria"), dict) else {}
      raw = obj.get("score")
      if raw is None and crit:
        raw = sum(float(v) for v in crit.values())
      val = max(0.0, min(10.0, float(raw)))
      self.metrics.emit("judge", label=st.label, score=val, criteria=crit)
      return val, str(obj.get("reasons", ""))[:600]
    except (ValueError, TypeError):
      self.metrics.emit("judge_unparsed", label=st.label, reply=text[:300])
      return None, ""  # no judgement: counts as 0 in the tuple, never as a veto

  def score_agreement(self, states):
    pool = [s for s in states if s.valid and s.score.gate == 1 and s.values]
    for s in states:
      if not self.on["agreement"]:
        s.score.agreement = 0.0
        continue
      others = [o.values for o in pool if o is not s and o.sha != s.sha]
      s.score.agreement = score_mod.agreement(s.values, others, self.cfg["agree_rtol"],
                                              continuous=self.scheme.weighted)

  def integrity(self, base_sha, sha, rule):
    if not self.ws.unchanged(self.eval_tag, sha, FROZEN):
      return "changed task.md, spec.md or eval.py against the eval tag"
    bad = [f for f in self.ws.changed_files(base_sha, sha) if allowed(rule, f) is None]
    return f"changed files outside {WRITE_RULES[rule]}: {bad[:5]}" if bad else ""

  # -- loop ---------------------------------------------------------------------
  def main_state_text(self):
    m = self.main
    if m.score.gate < 0:
      return "main has no solution yet."
    failed = [c for c in (m.eval or {}).get("checks", []) if not c.get("ok")]
    lost = {k: v["message"] for k, v in m.attacks.items() if not v["survived"]}
    sc = m.score
    return (f"score: gate {sc.gate}, checks {sc.checks:.2f}, agreement {sc.agreement:.2f}, survived "
            f"{sc.survived:.2f}, judge {sc.judge:g}/10"
            + (f", progress {sc.progress:.3f} (a candidate needs +{self.scheme.min_gain:g})"
               if self.scheme.weighted else "") + "\n"
            f"failed eval checks: {json.dumps(failed)[:2500]}\n"
            f"attacks not survived: {json.dumps(lost)[:2500]}\n"
            f"judge: {m.judge_reasons}\n"
            f"solution files: {', '.join(self.ws.files('main', 'solution')) or 'none'}")

  async def candidate(self, role, label, it, j):
    base = self.ws.head()
    wt = self.ws.worktree_add(label, "main")
    st = State(label, None, wt)
    if role == "refiner":
      system, hint = prompts.REFINER, "Refine main's solution."
    else:
      system = prompts.WORKER
      if self.main.score.gate < 0:
        hint = "Work independently; choose your own approach."
      elif j == 0:
        hint = "Improve main's solution where it is weakest."
      else:
        hint = ("You may restructure or rewrite main's solution; an independent computation of the "
                "key values is valuable.")
    notes = (self.ws.path / "notes.md").read_text()
    spec = (self.ws.path / "spec.md").read_text(errors="replace")
    user = prompts.WORKER_CONTEXT.format(task=self.task_md(), spec=spec[:20000],
                                         main_state=self.main_state_text(),
                                         notes=notes[-6000:], label=label, hint=hint)
    summary = await self.agent(role, system, user, wt, label=label)
    if summary.strip():
      (wt / "solution").mkdir(exist_ok=True)
      (wt / "solution" / "SUMMARY.md").write_text(summary.strip() + "\n")
    st.sha = self.ws.commit(wt, f"{role}: {label}") or self.ws.head(wt)
    if st.sha == base:
      st.valid, st.reason = False, "no change"
    else:
      st.reason = self.integrity(base, st.sha, role)
      st.valid = not st.reason
    if not st.valid:
      self.metrics.emit("candidate_invalid", label=label, reason=st.reason)
    return st

  async def critic_context(self):
    """What the Critic would otherwise look up: main's outputs, P1 items, check results."""
    m = self.main
    files = await self.box.outputs(m.label)
    p1 = [it for it in self.book.items if it["importance"] == 1]
    checks = (m.eval or {}).get("checks", [])
    return (self.task_md()
            + "\n# Main's output files (path, bytes)\n"
            + "\n".join(f"- {p} ({n})" for p, n in files[:80])
            + "\n\n# P1 spec items (attack these first)\n"
            + "\n".join(f"- ({it['kind']}) {it['text']}" for it in p1)
            + "\n\n# Eval checks on main\n"
            + "\n".join(f"- [P{c.get('importance', '?')}] {c.get('name')}: "
                         f"{'ok' if c.get('ok') else 'FAILED'} {str(c.get('detail', ''))[:120]}"
                         for c in checks)
            + (f"\n\n# Judge on main\n{m.judge_reasons}" if m.judge_reasons else "")
            + "\n\nWrite the attacks now; inspect only what an attack needs.")

  async def critic_round(self, it):
    prefix = f"a{it}"
    system = (prompts.CRITIC.replace("{outputs_dir}", self.box.dir(self.main.label) + "/out")
              .replace("{k}", str(self.cfg["critic_k"])).replace("{prefix}", prefix))
    await self.agent("critic", system, await self.critic_context(), self.ws.path, label=prefix)
    attacks = sorted((self.ws.path / "attacks").glob(f"{prefix}_*.py"))
    if not attacks:
      self.metrics.emit("critic_empty", iteration=it)
    for extra in attacks[self.cfg["critic_k"]:]:
      extra.unlink()
    sha = self.ws.commit(self.ws.path, f"critic: iteration {it}")
    self.metrics.emit("critic", attacks=[p.name for p in attacks[: self.cfg["critic_k"]]], commit=sha)

  async def round(self, it, role, n):
    """One round of n candidates against main; returns True if main improved."""
    self.metrics.context["iteration"] = it
    tag = "i" if role == "worker" else "r"
    states = await asyncio.gather(*(self.candidate(role, f"{tag}{it}c{j}", it, j) for j in range(n)))
    valid = [s for s in states if s.valid]
    await asyncio.gather(*(self.evaluate(s) for s in valid))
    if self.main.score.gate >= 0:
      await self.evaluate(self.main, rerun=False)  # attacks may be new; judge is cached
    self.score_agreement(valid + ([self.main] if self.main.score.gate >= 0 else []))
    for s in valid + [self.main]:
      self.scheme.finish(s.score)
    key = self.scheme.key
    before, main_before = key(self.main.score), self.main.score
    best = max(valid, key=lambda s: key(s.score), default=None)
    accept = best is not None and (self.scheme.better(best.score, self.main.score)
                                   or not self.on["ratchet"])
    rows = []
    for s in states:
      decision = "accepted" if (accept and s is best) else ("invalid" if not s.valid else "discarded")
      if decision == "accepted":
        self.ws.merge_ff(s.sha)
        self.main = s
      elif s.sha and s.reason != "no change":
        self.attempts += 1
        self.ws.keep_attempt(self.attempts, s.sha)
      vrows, verified = self.verification(s.label, (s.eval or {}).get("checks", []))
      self.metrics.emit("candidate", label=s.label, commit=s.sha, decision=decision,
                        verified=verified, value_status={r["id"]: r["status"] for r in vrows},
                        score=s.score.as_dict(), key=list(key(s.score)), main_before=list(before),
                        main_before_score=main_before.as_dict(),
                        run_exit=(s.run or {}).get("exit_code"), eval_parsed=(s.eval or {}).get("ok"),
                        reason=s.reason, cost_total_usd=self.ledger.total())
      rows.append((s, decision))
    for s in states:
      self.ws.worktree_remove(s.tree)
    if accept and self.on["early_publish"]:
      await self.publish()
    self.record(it, rows)
    return accept and self.main is not main_before and key(self.main.score) > before

  def record(self, it, rows):
    cost = self.ledger.total()
    with (self.ws.path / "results.tsv").open("a") as f:
      for s, d in rows:
        k = s.score
        f.write(f"{it}\t{s.label}\t{(s.sha or '')[:10]}\t{k.gate}\t{k.agreement:.3f}\t{k.survived:.3f}\t"
                f"{k.judge:g}\t{k.checks:.3f}\t{k.progress:.4f}\t{d}\t"
                f"{'n/a' if cost is None else f'{cost:.4f}'}\t{time.monotonic() - self.t0:.0f}\n")
    with (self.ws.path / "notes.md").open("a") as f:
      f.write(f"\n## Round {it}\n")
      for s, d in rows:
        failed = [c.get("name") for c in (s.eval or {}).get("checks", []) if not c.get("ok")]
        f.write(f"- {s.label}: {d}, score {self.scheme.key(s.score)}"
                + (f", failed checks: {failed[:8]}" if failed else "")
                + (f", reason: {s.reason}" if s.reason else "") + "\n")
    self.ws.commit(self.ws.path, f"loop: round {it} results")

  async def phase_loop(self):
    self.metrics.context["phase"] = "loop"
    stale = 0
    for it in range(1, self.cfg["max_iterations"] + 1):
      why = self.stop_reason()
      if why:
        self.metrics.emit("loop_stop", reason=why, iteration=it)
        break
      if self.on["critic"] and self.main.score.gate == 1:
        self.metrics.context["iteration"] = it
        await self.critic_round(it)
      improved = await self.round(it, "worker", self.cfg["workers"])
      stale = 0 if improved else stale + 1
      if stale >= self.cfg["patience"]:
        self.metrics.emit("loop_stop", reason="patience", iteration=it)
        break

  async def phase_refine(self):
    self.metrics.context["phase"] = "refine"
    if not self.on["refine"] or self.main.score.gate < 0:
      return
    for r in range(1, self.cfg["refine_rounds"] + 1):
      why = self.stop_reason()
      if why:
        self.metrics.emit("loop_stop", reason=why, iteration=f"refine{r}")
        break
      await self.round(r, "refiner", 1)

  # -- output ---------------------------------------------------------------------
  async def publish(self):
    if self.main.score.gate < 0 or self.published_sha == self.main.sha:
      return
    done = await self.box.publish(self.main.label, self.deliverables)
    self.published_sha = self.main.sha
    self.metrics.emit("publish", commit=self.main.sha, files=done, key=list(self.scheme.key(self.main.score)))

  async def solve(self):
    ws = self.ws
    ws.init({"task.md": self.task_md(), "notes.md": "# Notes\n", "results.tsv": RESULTS_HEADER,
             "attacks/README.md": "Critic attacks: exit 0 = survived.\n",
             "solution/README.md": "solution/run.py writes the deliverables to $OUT_DIR.\n"})
    self.metrics.emit("run_start", run_id=self.run_id, config=self.cfg,
                      config_hash=config_mod.config_hash(self.cfg),
                      models={r: self.model_for(r) for r in config_mod.ROLES},
                      workspace=str(ws.path), time_left=self.s.time_left())
    await self.s.log(f"git-loop {self.run_id}: workspace {ws.path}")
    error = None
    try:
      await self.phase_spec()
      await self.phase_eval()
      await self.phase_loop()
      await self.phase_refine()
    except Exception as exc:  # keep what main has; never lose the deliverable
      error = f"{type(exc).__name__}: {exc}"
      self.metrics.emit("error", error=error[:2000])
    self.metrics.context["phase"] = "final"
    try:
      await self.publish()
    except Exception as exc:
      self.metrics.emit("error", error=f"publish: {exc}"[:2000])
    bundle = None
    try:
      bundle = ws.bundle(gitws.default_artifact_dir(self.env) / self.run_id / "workspace.bundle")
      data = bundle.read_bytes()
      chunks = self.metrics.emit_bundle(data) if len(data) <= 8 << 20 else 0
      self.metrics.emit("bundle", path=str(bundle), bytes=len(data), log_chunks=chunks,
                        sha256=hashlib.sha256(data).hexdigest())
    except Exception as exc:
      self.metrics.emit("error", error=f"bundle: {exc}"[:2000])
    summary = ws.read("solution/SUMMARY.md") or ""
    self.metrics.emit("run_end", main=self.main.sha, key=list(self.scheme.key(self.main.score)),
                      score=self.main.score.as_dict(), attempts=self.attempts, error=error,
                      seconds=round(time.monotonic() - self.t0, 1), **self.ledger.summary())
    return summary.strip() or self.s.final_message
