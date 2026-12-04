"""Labor-Ablauf: LAB_PLANNER -> SCIENTIST (parallel, topologisch) -> INTEGRATOR -> VERIFIER.

- Der Experiment-Graph läuft über lab.graph; Zyklen gehen an den Planner zurück.
- Experimente starten, sobald ihre bestätigten Abhängigkeiten fertig sind
  (vorläufige Abhängigkeiten blockieren nicht), unabhängige parallel.
- Liegt ein bestätigtes Ergebnis ausserhalb der Hypothese und hängen andere
  Experimente davon ab, plant der Planner neu.
- Eine Lückenliste des VERIFIER geht an den Planner; höchstens MAX_GAP_ROUNDS.
- Nur der INTEGRATOR schreibt Deliverables; Scientists nur in ihr expdir.
- Budget wird gemessen und geloggt, nie abgebrochen.
"""

import asyncio
import json
import os
import re

from lab import graph, prompts, units
from lab.agent import MODEL, WRAP_UP_SEC, agent, conversation
from lab.budget import Ledger
from lab.registry import Registry
from lab.tools import INTEGRATOR_TOOLS, READ_ONLY, TASK_TMP, TaskReader, Toolbox
from lab.trace import CONTEXT, NA, Tracer, set_context

MAX_PARALLEL = int(os.environ.get("LAB_MAX_PARALLEL", "3"))
MAX_CHECKERS = 4
MAX_REQUESTS = 7  # evaluator runs up to 8 at once; keep one slot for done
MAX_GAP_ROUNDS = 2
MAX_REPLANS = 3
MAX_CYCLE_RETRIES = 2
PLAN_SHARE = 0.08          # planner wraps up after this share of the time
EXPERIMENTS_UNTIL = 0.40   # experiments wrap up when this share is left
INTEGRATE_UNTIL = 0.15     # first integration wraps up when this share is left
VERIFY_UNTIL = 0.08
CHECKER_SEC = 600          # a UNIT_CHECKER call wraps up after this long
MIN_STEP_SEC = 300
FINDINGS_CHARS = 6000
GAP_TAGS = {"missing_part": "verifier_gap_missing_part", "wrong_value": "verifier_gap_wrong_value",
            "format": "verifier_gap_format"}

PLAN_FORMAT = """

## Reply format
Reply with one JSON object (you may wrap it in ```json ... ```):
{"experiments": [{"id": "E1", "question": "...", "discipline": "structural|civil|electrical|mechanical|general",
  "hypothesis": {"value": <number or text>, "range": [<low>, <high>] or null, "unit": "<unit or empty>"},
  "depends_on": [{"id": "E0", "provisional": true}]}],
 "deliverables": [{"path": "...", "format": "...", "content": "..."}]}
Experiment ids are short and unique. Up to %d experiments run at once; plan for about %d minutes of
experiment time in total."""

FINDINGS_FORMAT = """

## findings.json
Keep {expdir}/findings.json as one JSON object:
{"answer": "<short answer>", "value": <number or null>, "unit": "<unit>", "range": [<low>, <high>] or null,
 "confidence": "high|medium|low", "evidence": [{"source": "<file, page>", "register_ids": ["..."]}],
 "register_ids": ["..."], "conflicts": ["<register id: why>"], "todo": ["..."]}"""


def parse_json(text):
  """The first JSON object in `text` (fenced or bare), or None."""
  if not text:
    return None
  for m in re.finditer(r"```(?:json)?\s*(.*?)```", text, re.S):
    try:
      return json.loads(m.group(1))
    except ValueError:
      pass
  start = min([i for i in (text.find("{"), text.find("[")) if i >= 0], default=-1)
  if start < 0:
    return None
  dec = json.JSONDecoder()
  for i in range(start, len(text)):
    if text[i] in "{[":
      try:
        return dec.raw_decode(text[i:])[0]
      except ValueError:
        continue
  return None


def in_hypothesis(hyp, findings):
  """True/False if the result can be compared with the predicted range, else 'n/a'."""
  try:
    lo, hi = hyp["range"]
    v = float(findings["value"])
    hu, fu = hyp.get("unit") or "", findings.get("unit") or ""
    if hu != fu:
      v = units.quantity(v, fu).to(units.parse_unit(hu)).magnitude
    return float(lo) <= v <= float(hi)
  except Exception:
    return NA


def limit_session(session, n):
  sem = asyncio.Semaphore(n)
  orig = session.request

  async def request(kind, **fields):
    async with sem:
      return await orig(kind, **fields)

  session.request = request
  return session


class Lab:

  def __init__(self, session):
    self.session = limit_session(session, MAX_REQUESTS)
    sid = str(session.task.get("session") or "task")
    self.root = f"{os.environ.get('LAB_HARNESS_TMP', '/tmp/lab')}/{sid}"
    self.tracer = Tracer(task=sid, path=f"{self.root}/trace.jsonl")
    self.ledger = Ledger(MODEL, self.tracer)
    self.registry = Registry(f"{self.root}/register.json", TaskReader(self), self.unit_check,
                             self.tracer)
    self.total = session.time_left()
    self.experiments = {}  # id -> spec + state
    self.deliverables = []
    self.plan_messages = None
    self.checker_sem = asyncio.Semaphore(MAX_CHECKERS)
    self.replans = 0

  # ------------------------------------------------------------- time
  def until(self, share):
    return 0 if self.total is None else self.total * share

  def time_for(self, wrap_up):
    left = self.session.time_left()
    return left is None or left - wrap_up >= MIN_STEP_SEC

  def capped(self, until, seconds):
    """`until` for a step that should also stop after `seconds`."""
    left = self.session.time_left()
    return until if left is None else max(until, left - seconds)

  # ------------------------------------------------------- unit checker
  async def unit_check(self, request):
    token = set_context(role="unit_checker")
    try:
      return await self._unit_check(request)
    finally:
      CONTEXT.reset(token)

  async def _unit_check(self, request):
    async with self.checker_sem:
      system = prompts.fill(prompts.UNIT_CHECKER, workdir=self.session.workdir)
      prompt = ("Bash starts in " + self.session.workdir + ".\n\nRequest:\n"
                + json.dumps(request, indent=1)
                + '\n\nReply only with JSON: {"items": [ ... ]}, one item per requested id, '
                'each with "id" and either value, unit, quote (and name, edition, section for '
                'code values) or found: false with a reason.')
      msgs = conversation(system, prompt)
      tb = Toolbox(self, READ_ONLY)
      until = self.capped(self.until(0.02), CHECKER_SEC)
      text = await agent(self, msgs, tb.tools, tb, until)
      data = parse_json(text)
      if data is None and self.time_for(until):
        msgs.append({"role": "user", "content": "Reply again with only the JSON object."})
        data = parse_json(await agent(self, msgs, tb.tools, tb, until))
      if isinstance(data, list):
        data = {"items": data}
      if not isinstance(data, dict):
        raise ValueError("UNIT_CHECKER gave no JSON")
      return data

  # ------------------------------------------------------------ planner
  async def plan(self, prompt, until):
    set_context(role="lab_planner", experiment="_planner", discipline="general")
    tb = Toolbox(self, READ_ONLY)
    if self.plan_messages is None:
      system = prompts.fill(prompts.LAB_PLANNER, workdir=self.session.workdir)
      self.plan_messages = conversation(system, prompt)
    else:
      self.plan_messages.append({"role": "user", "content": prompt})
    for attempt in range(MAX_CYCLE_RETRIES + 2):
      text = await agent(self, self.plan_messages, tb.tools, tb, until)
      data = parse_json(text)
      if not isinstance(data, dict) or not isinstance(data.get("experiments"), list):
        if not self.time_for(until):
          return None
        self.plan_messages.append({"role": "user", "content":
                                   "Reply with the plan as one JSON object in the given format."})
        continue
      exps = [e for e in data["experiments"] if isinstance(e, dict) and e.get("id")]
      cycle = self._cycle(exps)
      if cycle:
        self.tracer.emit("error", "schedule_cycle", what="experiment graph", cycle=cycle)
        if attempt >= MAX_CYCLE_RETRIES or not self.time_for(until):
          return {"experiments": [], "deliverables": data.get("deliverables", [])}
        self.plan_messages.append({"role": "user", "content":
                                   f"The experiment dependencies form a cycle: "
                                   f"{' -> '.join(cycle + cycle[:1])}. Remove it and reply with "
                                   "the corrected JSON plan."})
        continue
      data["experiments"] = exps
      return data
    return None

  def _cycle(self, new_exps):
    specs = {**{k: v["spec"] for k, v in self.experiments.items()},
             **{e["id"]: e for e in new_exps}}
    edges = []
    for eid, e in specs.items():
      for d in e.get("depends_on") or []:
        did = d.get("id") if isinstance(d, dict) else d
        if did in specs:
          edges.append((did, eid))
    return graph.find_cycle(list(specs), edges)

  def merge(self, data, replace_unstarted=True):
    if data.get("deliverables"):
      self.deliverables = data["deliverables"]
    for e in data.get("experiments", []):
      old = self.experiments.get(e["id"])
      if old and old["state"] != "pending":
        continue  # running or done experiments keep their spec
      if old and not replace_unstarted:
        continue
      self.experiments[e["id"]] = {"spec": e, "state": "pending", "findings": None,
                                   "summary": "", "in_hypothesis": NA}

  # --------------------------------------------------------- scientists
  def deps(self, eid):
    out = []
    for d in self.experiments[eid]["spec"].get("depends_on") or []:
      if isinstance(d, dict):
        out.append((d.get("id"), bool(d.get("provisional"))))
      else:
        out.append((d, False))
    return [(i, p) for i, p in out if i in self.experiments]

  def ready(self, eid):
    for did, provisional in self.deps(eid):
      if self.experiments[did]["state"] != "done" and not provisional:
        return False
    return True

  def blocked(self, eid):
    """A confirmed dependency that is pending can still run; one that never can blocks."""
    for did, provisional in self.deps(eid):
      if not provisional and self.experiments[did]["state"] == "skipped":
        return True
    return False

  def dep_context(self, eid):
    parts = []
    for did, provisional in self.deps(eid):
      d = self.experiments[did]
      if d["state"] == "done":
        parts.append(f"### {did} (confirmed)\n{d['summary'][:2000]}\nfindings.json:\n"
                     f"{json.dumps(d['findings'], indent=1)[:FINDINGS_CHARS] if d['findings'] else NA}")
      else:
        parts.append(f"### {did} (provisional: the lead's prediction, not confirmed)\n"
                     f"{json.dumps(d['spec'].get('hypothesis'), default=str)}")
    return "\n\n".join(parts) or "none"

  async def run_experiment(self, eid, until):
    x = self.experiments[eid]
    spec = x["spec"]
    disc = spec.get("discipline") if spec.get("discipline") in prompts.DISCIPLINES else "general"
    set_context(role="scientist", experiment=eid, discipline=disc)
    self.ledger.start(eid, disc)
    expdir = f"{TASK_TMP}/exp/{re.sub(r'[^A-Za-z0-9_.-]', '_', eid)}"
    self.tracer.emit("experiment_start", None, question=spec.get("question", "")[:300],
                     hypothesis=spec.get("hypothesis"), depends_on=self.deps(eid))
    await self.session.exec(f"mkdir -p {expdir}")
    system = prompts.scientist_prompt(disc, self.session.workdir, expdir)
    prompt = (f"## Task\n{self.session.instruction}\n\n## Your experiment {eid}\n"
              f"{spec.get('question')}\n\n## The lead's hypothesis\n"
              f"{json.dumps(spec.get('hypothesis'), default=str)}\n\n## Findings you depend on\n"
              f"{self.dep_context(eid)}" + FINDINGS_FORMAT.replace("{expdir}", expdir))
    tb = Toolbox(self, ("bash", "read_file", "write_file") + prompts.DISCIPLINE_TOOLS[disc],
                 write_root=expdir)
    summary = ""
    try:
      summary = await agent(self, conversation(system, prompt), tb.tools, tb, until)
    except Exception as exc:  # one failed experiment must not stop the lab
      self.tracer.emit("error", None, what="experiment failed", error=f"{type(exc).__name__}: {exc}"[:500])
    findings = None
    try:
      findings = json.loads((await self.session.read_file(f"{expdir}/findings.json")).decode())
    except Exception:
      findings = None
    x.update(state="done", summary=summary or "", findings=findings, expdir=expdir)
    x["in_hypothesis"] = in_hypothesis(spec.get("hypothesis") or {}, findings or {})
    e = self.ledger.exp.get(eid, {})
    self.tracer.emit("experiment_end", None,
                     status="confirmed" if findings else "no_findings",
                     in_hypothesis=x["in_hypothesis"], would_abort=e.get("would_abort", False),
                     cost_usd=None if self.ledger.prices is None else round(e.get("cost", 0), 6),
                     unit_checker_cost_usd=(e.get("by_role", {}).get("unit_checker") or {}).get("cost"))

  async def run_experiments(self, until, gap_round=0):
    running = {}
    while True:
      for eid, x in self.experiments.items():
        if x["state"] == "pending" and self.blocked(eid):
          x["state"] = "skipped"
          self.tracer.emit("experiment_end", None, status="skipped", reason="dependency skipped",
                           experiment_id=eid)
      can_start = self.time_for(until)
      ready = [eid for eid, x in self.experiments.items()
               if x["state"] == "pending" and self.ready(eid)] if can_start else []
      for eid in ready[: max(0, MAX_PARALLEL - len(running))]:
        self.experiments[eid]["state"] = "running"
        running[asyncio.create_task(self.run_experiment(eid, until))] = eid
      if not running:
        for eid, x in self.experiments.items():
          if x["state"] == "pending":
            x["state"] = "skipped"
            set_context(role="lab", experiment=eid, discipline=x["spec"].get("discipline", NA))
            self.tracer.emit("experiment_end", None, status="skipped",
                             reason="no time" if not can_start else "dependencies never ran")
            set_context(role="lab", experiment="_lab", discipline=NA)
        return
      done, _ = await asyncio.wait(list(running), return_when=asyncio.FIRST_COMPLETED)
      for t in done:
        eid = running.pop(t)
        try:
          t.result()
        except Exception as exc:  # e.g. the task container refused a request
          x = self.experiments[eid]
          x.update(state="done", summary=x.get("summary") or "", findings=x.get("findings"))
          self.tracer.emit("error", None, what=f"experiment {eid} crashed",
                           error=f"{type(exc).__name__}: {exc}"[:500])
          continue
        await self.maybe_replan(eid, until)

  async def maybe_replan(self, eid, until):
    x = self.experiments[eid]
    dependents = [k for k in self.experiments if any(d == eid for d, _ in self.deps(k))]
    if x["in_hypothesis"] is not False or not dependents or self.replans >= MAX_REPLANS:
      return
    if not self.time_for(until):
      return
    self.replans += 1
    token = set_context(role="lab_planner", experiment="_planner", discipline="general")
    try:
      await self._replan(eid, dependents, until)
    finally:
      CONTEXT.reset(token)

  async def _replan(self, eid, dependents, until):
    self.tracer.emit("replan", None, trigger=eid, dependents=dependents)
    status = {k: {"state": v["state"], "question": v["spec"].get("question"),
                  "hypothesis": v["spec"].get("hypothesis"),
                  "result": (v["findings"] or {}).get("answer") if v["findings"] else None,
                  "value": (v["findings"] or {}).get("value") if v["findings"] else None,
                  "unit": (v["findings"] or {}).get("unit") if v["findings"] else None,
                  "in_hypothesis": v["in_hypothesis"]} for k, v in self.experiments.items()}
    data = await self.plan(
        f"Status of all experiments:\n{json.dumps(status, indent=1, default=str)}\n\n"
        f"The confirmed result of {eid} falls outside your predicted range. Replan the "
        "experiments that depend on it. Reply with the full JSON plan; experiments already "
        "running or done keep their ids and cannot change; use new ids for repeats.",
        self.capped(until, 900))
    if data:
      self.merge(data)

  # ----------------------------------------------------- integrate/verify
  def findings_text(self, ids=None):
    parts = []
    for eid, x in self.experiments.items():
      if ids is not None and eid not in ids:
        continue
      if x["state"] != "done":
        parts.append(f"### {eid}: {x['state']} (no findings)\n{x['spec'].get('question')}")
        continue
      parts.append(f"### {eid} ({x['spec'].get('discipline')}): {x['spec'].get('question')}\n"
                   f"in hypothesis: {x['in_hypothesis']}\nsummary:\n{x['summary'][:3000]}\n"
                   f"findings.json:\n{json.dumps(x['findings'], indent=1, default=str)[:FINDINGS_CHARS] if x['findings'] else NA}")
    return "\n\n".join(parts)

  def register_text(self):
    rows = self.registry.summary()
    ver = [r for r in rows if r["status"] == "verified"]
    other = [r for r in rows if r["status"] != "verified"]
    return (f"verified ({len(ver)}):\n{json.dumps(ver, default=str)[:20000]}\n\n"
            f"not verified ({len(other)}) - do not use, report where they matter:\n"
            f"{json.dumps(other, default=str)[:5000]}")

  def classify_gaps(self, verdict):
    gaps = [g.strip() for g in re.split(r"\n\s*(?=\d+[.)]\s)", "\n" + verdict) if g.strip()]
    for g in gaps:
      m = re.search(r"\[(missing_part|wrong_value|format)\]", g)
      if m:
        cat = GAP_TAGS[m.group(1)]
      elif re.search(r"\b(format|path|extension|header|column|file name|sheet)\b", g, re.I):
        cat = "verifier_gap_format"
      elif re.search(r"\b(wrong|incorrect|should be|differs|mismatch|inconsistent|error)\b", g, re.I):
        cat = "verifier_gap_wrong_value"
      elif re.search(r"\b(missing|absent|not included|does not include|lacks|no )\b", g, re.I):
        cat = "verifier_gap_missing_part"
      else:
        cat = None
      self.tracer.emit("verifier_gap", cat, gap=g[:400])
    return gaps

  async def solve(self):
    task = self.session.instruction
    set_context(role="lab", experiment="_lab", discipline=NA)
    self.tracer.emit("task_start", None, workdir=self.session.workdir,
                     time_limit_sec=self.total, model=MODEL)
    for pseudo in ("_planner", "_integrator", "_verifier"):
      self.ledger.start(pseudo, "general")
    minutes = int((self.total or 21600) * (1 - PLAN_SHARE - EXPERIMENTS_UNTIL) / 60)
    data = await self.plan(task + PLAN_FORMAT % (MAX_PARALLEL, minutes),
                           self.until(1 - PLAN_SHARE))
    if data:
      self.merge(data)
    await self.session.log(f"plan: {len(self.experiments)} experiments, "
                           f"{len(self.deliverables)} deliverables")
    await self.run_experiments(self.until(EXPERIMENTS_UNTIL))
    # integrator
    set_context(role="integrator", experiment="_integrator", discipline="general")
    system = prompts.fill(prompts.INTEGRATOR, workdir=self.session.workdir)
    tb = Toolbox(self, INTEGRATOR_TOOLS)
    work = conversation(system, f"## Task\n{task}\n\n## Deliverables\n"
                        f"{json.dumps(self.deliverables, indent=1)}\n\n## Findings\n"
                        f"{self.findings_text()}\n\n## Register\n{self.register_text()}")
    summary = await agent(self, work, tb.tools, tb, self.until(INTEGRATE_UNTIL), final=True)
    plan_text = json.dumps({"deliverables": self.deliverables,
                            "experiments": {k: v["spec"] for k, v in self.experiments.items()}},
                           indent=1, default=str)[:30000]
    for round_ in range(1, MAX_GAP_ROUNDS + 1):
      if not self.time_for(self.until(VERIFY_UNTIL)):
        break
      set_context(role="verifier", experiment="_verifier", discipline="general")
      vsys = prompts.fill(prompts.VERIFIER, workdir=self.session.workdir)
      verdict = await agent(
          self, conversation(vsys, f"## Task\n{task}\n\n## Plan\n{plan_text}\n\n## The engineer's "
                             f"summary\n{summary}\n\nIf you list gaps, start each with "
                             "[missing_part], [wrong_value] or [format]."),
          defs_read_only(self), Toolbox(self, READ_ONLY), self.until(VERIFY_UNTIL))
      await self.session.log(f"verifier round {round_}: {verdict[:1000]}")
      if verdict.strip("*_. \r\n\t").upper() in ("", "PASS"):
        self.tracer.emit("verifier_gap", None, round=round_, verdict="PASS")
        break
      gaps = self.classify_gaps(verdict)
      if not self.time_for(WRAP_UP_SEC * 2):
        break
      before = set(self.experiments)
      data = await self.plan(
          f"The verifier reports these gaps:\n{verdict}\n\nPlan only the experiments needed to "
          "close them (new ids), as the JSON plan. An empty experiment list is fine if the "
          "integrator can close the gaps from the existing findings.",
          self.capped(self.until(VERIFY_UNTIL), 900))
      if data:
        self.merge(data, replace_unstarted=False)
      new = set(self.experiments) - before
      if new:
        await self.run_experiments(self.capped(self.until(VERIFY_UNTIL), 3600), gap_round=round_)
      set_context(role="integrator", experiment="_integrator", discipline="general")
      new_findings = self.findings_text(new) if new else ""
      work.append({"role": "user", "content":
                   f"A reviewer checked your files and found these gaps:\n{verdict}\n\n"
                   f"New findings:\n{new_findings or 'none'}\n\nRegister now:\n"
                   f"{self.register_text()}\n\nFix the gaps, then reply with your updated summary."})
      summary = await agent(self, work, tb.tools, tb, WRAP_UP_SEC, final=True) or summary
      self.tracer.emit("verifier_gap", None, round=round_, n_gaps=len(gaps), new_experiments=sorted(new))
    set_context(role="lab", experiment="_lab", discipline=NA)
    led = self.ledger.summary()
    self.tracer.emit("task_end", None, score=NA, cost=led["total"], cost_by_role=led["by_role"],
                     experiments={k: {"state": v["state"], "in_hypothesis": v["in_hypothesis"],
                                      "would_abort": self.ledger.exp.get(k, {}).get("would_abort", False)}
                                  for k, v in self.experiments.items()},
                     register={s: sum(1 for e in self.registry.entries.values() if e["status"] == s)
                               for s in ("verified", "pending", "conflict", "rejected")})
    return summary or self.session.final_message


def defs_read_only(lab):
  return Toolbox(lab, READ_ONLY).tools


async def solve(session):
  return await Lab(session).solve()
