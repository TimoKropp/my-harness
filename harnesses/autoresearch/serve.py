"""autoresearch: one researcher in a keep-or-discard loop over a git ratchet.

  0. setup     research dir in the task container (calculations.md, results.md,
               calc_runner.py, extract.py), git workspace in the serve container
  0b. survey   every project file is read once and summarized into summaries.md
               (path + summary, each smaller than its file); not time-boxed
  1. rubric    a fresh session writes the frozen validation set (rubric.json, tag eval/v1)
               and the list of deliverable paths
  2. iterate   researcher session (inspect, then edit -> run -> evaluate -> insight)
               within a time and cost budget (start 10 min); then a fresh evaluator
               session scores the state on the rubric (val_score) and judges the
               new insights. The last 20 % of each iteration is the finalize step:
               no more reading, every deliverable must exist (placeholders if not).
               Better than main: kept (main moves). Otherwise:
               discarded (calculations and deliverables reset to main;
               results.md stays). No improvement: next budget x1.5.
  3. publish   main's deliverables are in place; final_message from the best evaluation

Every event is a line `AUTORESEARCH {json}` in the serve log and in
<work root>/<run>/metrics.jsonl; plot.py draws score and cost over time.
"""

import datetime
import json
import math
import os
import pathlib
import re
import shlex
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import taskbridge  # noqa: E402

import agent  # noqa: E402
import access  # noqa: E402
import calc_runner  # noqa: E402
import survey  # noqa: E402
import prompts  # noqa: E402
from workspace import Workspace, default_root  # noqa: E402

PREFIX = "AUTORESEARCH "


def env_float(name, default):
  v = os.environ.get(name)
  return float(v) if v not in (None, "") else default


CFG = {
    "start_sec": env_float("AR_START_SEC", 600),     # first iteration: 10 min
    "start_cost": env_float("AR_START_COST", 1.0),   # USD per iteration at the start
    "growth": env_float("AR_GROWTH", 1.5),           # budget factor after a plateau
    "plateau": int(env_float("AR_PLATEAU", 1)),      # iterations without improvement
    "rubric_sec": env_float("AR_RUBRIC_SEC", 300),
    "eval_sec": env_float("AR_EVAL_SEC", 420),  # checks are recomputed, which takes time
    # share of val_score that is paid only if every check item passes (hard limits gate the score)
    "gate_weight": env_float("AR_GATE_WEIGHT", 0.6),
    # soft gate: a check `margin` short of its limit (relative) counts exp(margin / tau)
    "gate_tau": env_float("AR_GATE_TAU", 0.1),
    # keep only if val_score beats the best by more than this (LLM-scored items are noisy)
    "keep_eps": env_float("AR_KEEP_EPS", 0.005),
    "calc_max_lines": int(env_float("AR_CALC_MAX_LINES", 300)),  # code lines per calculation block
    "reserve_sec": env_float("AR_RESERVE_SEC", 300),  # kept free before the task deadline
    "max_cost": env_float("AR_MAX_COST", 25.0),       # USD for the whole run
    "max_iters": int(env_float("AR_MAX_ITERS", 50)),
    "no_limit_sec": env_float("AR_NO_LIMIT_SEC", 6 * 3600),  # if the task has no time limit
    "max_sec": env_float("AR_MAX_SEC", 0),  # own cap on the run time (0: the task's limit)
    "survey_share": env_float("AR_SURVEY_SHARE", 0.4),  # safety: survey ends by this share of the run
    # finalize (result only) = the last max(finalize_min_sec, finalize_share x iteration) of an
    # iteration: 5 min until 20 % is longer (iterations over 25 min), never the whole iteration
    "finalize_share": env_float("AR_FINALIZE_SHARE", 0.2),
    "finalize_min_sec": env_float("AR_FINALIZE_MIN_SEC", 300),
    "research_dir": os.environ.get("AR_RESEARCH_DIR", "/tmp/autoresearch"),
    "max_output_tokens": int(env_float("MAX_OUTPUT_TOKENS", 32000)),
}
MAX_FILE = 4 << 20  # deliverables larger than this are not versioned
STEP_OF_TOOL = {"read_summaries": "summaries", "write_decisions": "decisions",
                "bash": "inspect", "read_file": "inspect", "show_diff": "inspect",
                "edit_file": "edit", "write_file": "edit",
                "run_calculations": "execute", "add_insight": "insight"}


def load_prices():
  try:
    data = json.loads((HERE / "prices.json").read_text())
    return {k: v for k, v in data.items() if not k.startswith("_")}
  except (OSError, ValueError):
    return {}


class Ledger:
  """List-price cost from token counts; `known` is False for a model without a price."""

  def __init__(self, model):
    self.price = load_prices().get(model.split("/")[-1])
    self.known = self.price is not None
    self.cost = 0.0
    self.tokens = {"input": 0, "cache": 0, "output": 0, "calls": 0}

  def add(self, inp, out, cache):
    self.tokens["input"] += inp
    self.tokens["output"] += out
    self.tokens["cache"] += cache
    self.tokens["calls"] += 1
    if not self.known:
      return None
    c = (inp - cache) * self.price["p_in"] + cache * self.price["p_cache"] + out * self.price["p_out"]
    self.cost += c
    return c

  def total(self):
    return self.cost if self.known else None


def parse_json(text):
  """The last JSON object in a reply (fenced or bare), or None."""
  text = text or ""
  cands = re.findall(r"```(?:json)?\s*\n(.*?)```", text, re.S)
  if "{" in text:
    cands.append(text[text.index("{"): text.rindex("}") + 1])
  for c in reversed(cands):
    try:
      v = json.loads(c)
      if isinstance(v, dict):
        return v
    except ValueError:
      continue
  return None


def score01(v):
  try:
    return max(0.0, min(1.0, float(v)))
  except (TypeError, ValueError):
    return 0.0


def check_passed(item_id, score, checks):
  """Whether a check item passed: only a verdict computed from code counts (run_checks).

  A check without one failed: the evaluator could not recompute it.
  """
  c = checks.get(item_id)
  if isinstance(c, dict) and "pass" in c:
    return c["pass"] is True or str(c["pass"]).lower() == "true"
  if isinstance(c, bool):
    return c
  return False


SENSES = {"<=": lambda v, l: v <= l, "<": lambda v, l: v < l, ">=": lambda v, l: v >= l,
          ">": lambda v, l: v > l, "==": lambda v, l: abs(v - l) <= 0.01 * max(abs(l), 1e-9)}


def check_verdict(result):
  """{"value", "limit", "sense"} computed by a check's code -> verdict dict.

  margin: signed relative slack, (limit - value) / |limit| for <=, the opposite for >=
  (> 0 passes with room, < 0 is the relative violation).
  """
  try:
    v, l = float(result["value"]), float(result["limit"])
    sense = str(result.get("sense", "<=")).strip()
    ok = SENSES[sense](v, l)
  except (KeyError, TypeError, ValueError) as exc:
    return {"pass": False, "error": f"result must hold numeric value, limit and sense "
            f"(<=, >=, ==): {exc}"}
  scale = abs(l) or 1.0
  margin = (l - v) / scale if sense in ("<=", "<") else (v - l) / scale if sense in (">=", ">") \
      else -abs(v - l) / scale
  return {"value": v, "limit": l, "sense": sense, "pass": ok, "margin": round(margin, 4) + 0.0}  # + 0.0: no -0.0


def objective_verdict(result):
  """{"value", "target", "sense": "min" | "max"} from the objective's code -> {"o": 0-1, ...}.

  min (e.g. cost): o = target / value; max: o = value / target; capped at 1. The target is the
  best value one can hope for (a lower bound for a cost), fixed in the saved code.
  """
  try:
    v, t = float(result["value"]), float(result["target"])
    sense = str(result.get("sense", "min")).strip().lower()
    if sense not in ("min", "max") or v <= 0 or t <= 0:
      raise ValueError(f"need sense min/max and positive value and target, got {v}, {t}, {sense}")
    o = t / v if sense == "min" else v / t
  except (KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
    return {"o": 0.0, "pass": False, "error": f"result must hold numeric value and target and "
            f"sense min or max: {exc}"}
  return {"value": v, "target": t, "sense": sense, "o": round(max(0.0, min(1.0, o)), 4),
          "pass": True}


GATED = ("check", "objective")  # item kinds scored by code (write_check), not by opinion
NO_CODE_MARGIN = -0.5  # a check that could not be recomputed counts as 50 % over its limit


def check_credit(verdict, tau):
  """Credit of one check, 0-1: 1 if it holds, exp(margin / tau) if it is short by `margin`."""
  if not isinstance(verdict, dict):
    return math.exp(NO_CODE_MARGIN / tau)
  margin = verdict.get("margin")
  passed = verdict.get("pass") is True or str(verdict.get("pass")).lower() == "true"
  if passed:
    return 1.0
  if not isinstance(margin, (int, float)) or margin >= 0:
    margin = NO_CODE_MARGIN  # failed without a usable margin
  return math.exp(max(margin, -50 * tau) / tau)


def val_score(rubric, scores, checks, gate_weight, tau=0.1):
  """Continuous val_score: (val, S, failed check ids, G, O).

    val = (1 - g) * S + g * S * G * O
    S  weighted mean of all items; "check" items count with their credit and the
       "objective" item with O (both from code), the rest with the reviewer's 0-1 score
    G  soft gate: geometric mean of the check credits, 1 only if every check holds; a
       check 10 % over its limit gives 0.37 (tau 0.1), so getting closer always pays
    O  objective factor 0-1 from the "objective" item (e.g. target cost / cost), 1 if none
  Mirrors the grader's 0.4 p + 0.6 [all hard checks hold] O', but without the jumps.
  """
  credits = {i["id"]: check_credit(checks.get(i["id"]), tau) for i in rubric if i.get("kind") == "check"}
  objective = [i for i in rubric if i.get("kind") == "objective"]
  o = 1.0
  if objective:
    v = checks.get(objective[0]["id"])
    o = score01(v.get("o")) if isinstance(v, dict) and "o" in v else 0.0
  total = sum(i["weight"] for i in rubric) or 1.0

  def item(i):
    if i.get("kind") == "check":
      return credits[i["id"]]
    if i.get("kind") == "objective":
      return o
    return score01(scores.get(i["id"], 0))

  s = sum(i["weight"] * item(i) for i in rubric) / total
  failed = [rid for rid, c in credits.items() if c < 1.0]
  g = math.exp(sum(math.log(max(c, 1e-300)) for c in credits.values()) / len(credits)) if credits else 1.0
  if not credits and not objective:
    return s, s, [], 1.0, 1.0
  return (1 - gate_weight) * s + gate_weight * s * g * o, s, failed, g, o


def apply_evidence(rubric, scores, found):
  """Judged items (not check/objective) keep a score above 0 only with at least one quote
  that was found in the deliverables. Returns (scores, ids cut to 0 for lack of evidence)."""
  out, cut = dict(scores), []
  for i in rubric:
    rid = i["id"]
    if i.get("kind") in GATED or score01(out.get(rid, 0)) == 0:
      continue
    if (found.get(rid) or {}).get("verified", 0) < 1:
      out[rid] = 0.0
      cut.append(rid)
  return out, cut


def is_better(val, present, best, best_present, eps=0.0):
  """Keep rule: a higher val_score; on a tie, the newer attempt unless it has fewer of the
  required deliverables.

  The newer attempt was made with more evaluator feedback (run 5 discarded a
  better-structured second iteration on a 1.000 tie). On a tie with fewer
  deliverables the older state stays (run 2: never lose a package to an empty one).
  """
  if best is None:
    return True
  if val > best + eps:
    return True
  return abs(val - best) <= eps and present >= best_present


def keep_decision(parsed, val, present, best, best_present, eps=0.0):
  """Keep or discard. An unparsed evaluation is no verdict: it keeps the attempt only
  if there is no best state yet or the attempt has more required deliverables.

  (Smoke check: a correct first attempt was discarded on an unparsed evaluation and
  its file deleted.)
  """
  if parsed:
    return is_better(val, present, best, best_present, eps)
  return best is None or present > best_present


def instruction_paths(text):
  return sorted(set(re.findall(r"(?<![\w.~])(/[\w.\-/]+\.[A-Za-z0-9]{1,6})\b", text or "")))


class AutoResearch:
  def __init__(self, session):
    self.s = session
    self.model = os.environ["MODEL_NAME"]
    self.effort = os.environ.get("REASONING_EFFORT") or "high"
    self.max_out = CFG["max_output_tokens"]
    self.ledger = Ledger(self.model)
    self.t0 = time.monotonic()
    left = session.time_left()
    self.deadline = self.t0 + (left if left is not None else CFG["no_limit_sec"])
    if CFG["max_sec"] > 0:
      self.deadline = min(self.deadline, self.t0 + CFG["max_sec"])
    # fixed phases shrink with a short task (the kit's smoke task has 10 min)
    total = self.deadline - self.t0
    self.rubric_sec = min(CFG["rubric_sec"], 0.10 * total)
    self.eval_sec = min(CFG["eval_sec"], 0.15 * total)
    self.reserve_sec = min(CFG["reserve_sec"], 0.05 * total)
    run_id = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    self.base = default_root() / run_id
    self.ws = Workspace(self.base / "ws")
    self.metrics = self.base / "metrics.jsonl"
    self.rd = CFG["research_dir"].rstrip("/")
    self.workdir = session.workdir or "/"
    self.context = {}
    self.results_log = ""
    self.insight_n = 0
    self.iter_insights = []
    self.iter_start, self.iter_seconds, self.iter_changes, self.cap_sent = time.monotonic(), 1.0, 0, set()
    self.rubric = []
    self.summaries = ""
    self.expected = []  # deliverable paths named by the task
    self.finalizing = False
    self.gate = "open"
    self.best = None
    self.best_eval = None
    self.best_present = 0  # required deliverables present in the best state
    self.preexisting = set()
    self.access = access.Access(self.workdir, self.rd, ())
    self.decision_n = 0
    self.slowest_call = 0.0  # seconds, longest model call so far (agent.run_agent)

  # -- plumbing ---------------------------------------------------------------
  def emit(self, event, **fields):
    rec = {"t": round(time.monotonic() - self.t0, 2), "event": event, **self.context, **fields}
    line = json.dumps(rec, ensure_ascii=False, default=str)
    self.metrics.parent.mkdir(parents=True, exist_ok=True)
    with self.metrics.open("a") as f:
      f.write(line + "\n")
    print(PREFIX + line, flush=True)
    return rec

  async def log(self, text):
    await self.s.log(text)

  async def book(self, role, usage):
    if not usage:
      return
    det = getattr(usage, "prompt_tokens_details", None)
    cache = getattr(det, "cached_tokens", 0) or 0
    cost = self.ledger.add(usage.prompt_tokens, usage.completion_tokens, cache)
    self.emit("model_call", role=role, input=usage.prompt_tokens, cache=cache,
              output=usage.completion_tokens, cost_usd=cost, cost_total_usd=self.ledger.total())
    await self.s.usage(self.model, usage.prompt_tokens, usage.completion_tokens, cache)

  def phase(self, name, **fields):
    self.context["phase"] = name
    self.emit("phase", name=name, **fields)

  async def sh(self, command, timeout=120):
    try:
      return await self.s.exec(command, timeout_sec=min(int(timeout), 600))
    except taskbridge.TaskError as exc:
      return {"exit_code": -1, "output": f"error: {exc}"}

  async def cread(self, path):
    try:
      return await self.s.read_file(path)
    except taskbridge.TaskError:
      return None

  def left(self):
    return self.deadline - time.monotonic()

  # -- setup ------------------------------------------------------------------
  async def setup(self):
    self.base.mkdir(parents=True, exist_ok=True)
    rd = shlex.quote(self.rd)
    await self.sh(f"mkdir -p {rd}/lib {rd}/intermediate && touch {rd}/.start")
    r = await self.sh(f"find {shlex.quote(self.workdir)} -type f -not -path '*/.git/*' "
                      f"2>/dev/null | head -20000", 120)
    self.preexisting = set(r.get("output", "").splitlines())
    self.access = access.Access(self.workdir, self.rd, self.preexisting)
    calcs = prompts.CALCULATIONS_TEMPLATE.format(workdir=self.workdir,
                                                 max_lines=CFG["calc_max_lines"])
    self.results_log = prompts.RESULTS_TEMPLATE
    await self.s.write_file(f"{self.rd}/calc_runner.py", (HERE / "calc_runner.py").read_bytes())
    await self.s.write_file(f"{self.rd}/extract.py", (HERE / "extract.py").read_bytes())
    await self.s.write_file(f"{self.rd}/evidence.py", (HERE / "evidence.py").read_bytes())
    await self.s.write_file(f"{self.rd}/calculations.md", calcs)
    await self.s.write_file(f"{self.rd}/results.md", self.results_log)
    self.ws.init({"task.md": self.s.instruction, "calculations.md": calcs,
                  "results.md": self.results_log, "calc_results.json": "{}\n"})
    self.ws.tag("start")
    self.emit("run_start", model=self.model, cfg=CFG, workdir=self.workdir, rd=self.rd,
              workspace=str(self.ws.path), time_budget_sec=round(self.left()))

  # -- survey: every file read once ---------------------------------------------
  async def survey(self):
    self.phase("survey")
    total = self.deadline - self.t0
    deadline = self.t0 + CFG["survey_share"] * total
    text = await survey.Survey(self, f"{self.rd}/extract.py").run(deadline)
    self.summaries = text
    await self.s.write_file(f"{self.rd}/summaries.md", text)
    self.ws.write({"summaries.md": text})
    self.ws.commit("survey: summaries.md")

  # -- rubric (validation set) --------------------------------------------------
  async def make_rubric(self):
    self.phase("rubric")

    async def execute(name, args):
      return f"error: there is no tool named {name}"

    user = prompts.RUBRIC_USER.format(task=self.s.instruction,
                                      summaries=agent.clip(self.summaries, 60_000))
    text = await agent.run_agent(
        self, "rubric", prompts.RUBRIC_SYSTEM.format(workdir=self.workdir), user,
        [], execute, time.monotonic() + self.rubric_sec)  # summaries only, no file tools
    data = parse_json(text) or {}
    named = [p for p in data.get("deliverables", []) if isinstance(p, str) and p.startswith("/")]
    self.expected = sorted(set(named) | {p for p in instruction_paths(self.s.instruction)
                                         if p not in self.preexisting})
    items = [i for i in data.get("items", []) if isinstance(i, dict) and i.get("text")]
    for n, it in enumerate(items, 1):
      it["id"] = str(it.get("id") or f"R{n}")
      if not isinstance(it.get("levels"), dict) or it.get("kind") in GATED:
        it.pop("levels", None)
      try:
        it["weight"] = max(1.0, min(3.0, float(it.get("weight", 1))))
      except (TypeError, ValueError):
        it["weight"] = 1.0
    if not items:  # fallback: deliverables and values
      items = [{"id": f"R{n}", "weight": 3.0, "kind": "deliverable",
                "text": f"{p} exists, has the requested format and complete content"}
               for n, p in enumerate(instruction_paths(self.s.instruction), 1)]
      items.append({"id": f"R{len(items) + 1}", "weight": 3.0, "kind": "value",
                    "text": "Every value the task asks for is present, correct and in the requested unit"})
    self.rubric = items
    self.ws.write({"rubric.json": json.dumps({"items": items}, indent=1, ensure_ascii=False)})
    self.ws.commit("rubric: frozen validation set")
    self.ws.tag("eval/v1")
    self.access = access.Access(self.workdir, self.rd, self.preexisting,
                                {os.path.dirname(p) for p in self.expected})
    self.emit("rubric", items=len(items), fallback=not data.get("items"), deliverables=self.expected)

  def rubric_text(self):
    lines = []
    for i in self.rubric:
      lines.append(f"- {i['id']} (weight {i['weight']:g}, {i.get('kind', '')}): {i['text']}")
      levels = i.get("levels")
      if isinstance(levels, dict) and levels:
        lines += [f"    {k}: {v}" for k, v in sorted(levels.items(), key=lambda kv: -score01(kv[0]))]
    return "\n".join(lines)

  # -- tools --------------------------------------------------------------------
  async def basic_tool(self, name, args):
    if name == "bash":
      r = await self.sh(args["command"])
      return f"exit code {r['exit_code']}\n{r['output']}"
    if name == "read_file":
      data = await self.cread(args["path"])
      return "error: cannot read " + args["path"] if data is None else data.decode("utf-8", "replace")
    return f"error: there is no tool named {name}"

  def protected(self, path):
    p = os.path.normpath(path if path.startswith("/") else os.path.join(self.workdir, path))
    return (p in {f"{self.rd}/{n}" for n in ("results.md", "calc_runner.py", "calc_results.json",
                                              "summaries.md", "extract.py", "evidence.py")}
            or p.startswith((f"{self.rd}/intermediate/", f"{self.rd}/checks/")))

  RESEARCH_NAMES = ("calculations.md", "results.md", "summaries.md", "calc_results.json")

  def resolve(self, path):
    """Absolute path; relative names of the research files mean the research folder."""
    if not path or path.startswith("/"):
      return path
    rel = os.path.normpath(path)
    if rel in self.RESEARCH_NAMES or rel.split("/")[0] in ("lib", "intermediate"):
      return f"{self.rd}/{rel}"
    return os.path.normpath(os.path.join(self.workdir, rel))

  async def research_tool(self, name, args):
    if isinstance(args.get("path"), str):
      args = {**args, "path": self.resolve(args["path"])}
    step = STEP_OF_TOOL.get(name, "inspect")
    arg = args.get("command") or args.get("path") or args.get("refs") or ""
    self.emit("step", step=step, tool=name, arg=str(arg)[:200])
    if self.finalizing and name == "read_file":
      return prompts.FINALIZE_REFUSE
    refused = self.gated(name)
    if refused:
      self.emit("gate_refused", tool=name, gate=self.gate)
      return refused
    refused = self.access_refused(name, args)
    if refused:
      self.emit("access_refused", tool=name, arg=str(arg)[:200], reason=refused[:60])
      return refused
    if step in ("edit", "execute"):
      self.iter_changes += 1
    result = await self.run_research_tool(name, args)
    return result + await self.finalize_note() + self.inspect_cap()

  def gated(self, name):
    """Order per iteration: read_summaries, then write_decisions, then everything else.

    The finalize step opens the gate: the result must be written in any case.
    """
    if self.gate != "open" and (self.finalizing or self.in_finalize()):
      self.gate = "open"
      self.emit("gate", gate="open", reason="finalize")
    if self.gate == "summaries" and name != "read_summaries":
      return prompts.GATE_SUMMARIES
    if self.gate == "decisions" and name not in ("write_decisions", "read_summaries"):
      return prompts.GATE_DECISIONS
    return None

  def access_refused(self, name, args):
    """Summaries first: no folder listings, project files only once the decisions name them."""
    try:
      if name == "bash":
        return self.access.bash(args["command"])
      if name == "read_file":
        return self.access.read(args["path"])
      if name in ("write_file", "edit_file"):
        return self.access.script(args["path"])
    except KeyError:
      return None
    return None

  def used(self):
    return (time.monotonic() - self.iter_start) / self.iter_seconds

  def finalize_sec(self, seconds=None):
    """Length of the finalize step for an iteration of `seconds` (default: the current one)."""
    seconds = self.iter_seconds if seconds is None else seconds
    return min(max(CFG["finalize_min_sec"], CFG["finalize_share"] * seconds), seconds)

  def in_finalize(self):
    return self.iter_start + self.iter_seconds - time.monotonic() <= self.finalize_sec()

  def inspect_cap(self):
    """A note on a tool result once 25 % and 50 % of the budget pass without any change."""
    due = [p for p in (25, 50) if self.used() * 100 >= p and p not in self.cap_sent]
    if self.iter_changes or not due or self.finalizing:
      return ""
    self.cap_sent.update(due)
    self.emit("inspect_cap", pct=due[-1])
    return "\n" + prompts.INSPECT_CAP.format(pct=due[-1])

  async def missing(self):
    """Expected deliverables that do not exist or are empty."""
    out = []
    for p in self.expected:
      r = await self.sh(f"test -s {shlex.quote(p)}", 30)
      if r.get("exit_code") != 0:
        out.append(p)
    return out

  async def finalize_note(self):
    """Switches to the finalize step once only finalize_sec() of the iteration is left."""
    if self.finalizing or not self.in_finalize():
      return ""
    self.finalizing = True
    miss = await self.missing()
    self.emit("finalize", missing=miss)
    return "\n" + prompts.FINALIZE.format(
        minutes=f"{self.finalize_sec() / 60:.0f}",
        missing=", ".join(miss) or "none (update them with your latest results)")

  async def placeholders(self):
    """Last resort after an iteration: a placeholder for each missing text or zip deliverable."""
    miss = await self.missing()
    made = []
    for p in miss:
      note = (f"Placeholder written by the loop: iteration {self.context.get('iteration')} "
              "ended without this deliverable.\n")
      ext = p.rsplit(".", 1)[-1].lower()
      if ext == "zip":
        q = shlex.quote(p)
        r = await self.sh(f"mkdir -p \"$(dirname {q})\" && python3 -c "
                          f"\"import zipfile,sys; zipfile.ZipFile(sys.argv[1],'w').writestr("
                          f"'README.txt', sys.argv[2])\" {q} {shlex.quote(note)}", 60)
        if r.get("exit_code") == 0:
          made.append(p)
      elif ext in ("md", "txt", "csv", "json"):
        await self.s.write_file(p, note)
        made.append(p)
    if miss:
      self.emit("placeholders", missing=miss, written=made)

  async def run_research_tool(self, name, args):
    try:
      if name in ("bash", "read_file"):
        return await self.basic_tool(name, args)
      if name in ("write_file", "edit_file") and self.protected(args["path"]):
        return "error: this file is managed by the loop (results.md: use add_insight)"
      if name == "write_file":
        n = await self.s.write_file(args["path"], args["content"])
        return f"wrote {n} bytes to {args['path']}"
      if name == "edit_file":
        data = await self.cread(args["path"])
        if data is None:
          return f"error: cannot read {args['path']}"
        text = data.decode("utf-8", "replace")
        count = text.count(args["old"])
        if count != 1:
          return f"error: old text found {count} times; it must be unique (add surrounding lines)"
        await self.s.write_file(args["path"], text.replace(args["old"], args["new"], 1))
        return f"edited {args['path']}"
      if name == "run_calculations":
        return await self.run_calculations(args.get("refs", ""))
      if name == "add_insight":
        return await self.add_insight(args["text"], args.get("refs", ""))
      if name == "read_summaries":
        if self.gate == "summaries":
          self.gate = "decisions"
          self.emit("gate", gate="decisions")
        return self.summaries + "\n" + prompts.AFTER_SUMMARIES
      if name == "write_decisions":
        if self.gate == "summaries":
          return prompts.GATE_SUMMARIES
        k = self.context.get("iteration")
        self.decision_n += 1
        did = f"D{k}" + (f".{self.decision_n}" if self.decision_n > 1 else "")
        mins = (time.monotonic() - self.t0) / 60
        await self.append_results(f"### {did} · decisions of iteration {k} · t={mins:.0f} min\n"
                                  f"{args['text'].strip()}")
        self.access.decide(args["text"])
        files = sorted(os.path.basename(p) for p in self.access.named(self.access.decisions))
        self.emit("decisions", id=did, files=files)
        if self.gate == "decisions":
          self.gate = "open"
          self.emit("gate", gate="open")
        return (f"decisions {did} added to results.md; all tools are available now. Files you may "
                f"open: {', '.join(files) or 'none (add them with write_decisions)'}")
      if name == "show_diff":
        await self.snapshot()
        out = (self.ws.diff("--stat", "HEAD") + "\n" + self.ws.diff("HEAD", "--", "calculations.md")).strip()
        return out or "no changes against the best state"
    except (KeyError, taskbridge.TaskError, ValueError) as exc:
      return f"error: {type(exc).__name__}: {exc}"
    return f"error: there is no tool named {name}"

  async def run_calculations(self, refs=""):
    """Runs calculations.md; unchanged blocks come from intermediate/ (cached)."""
    refs = ",".join(re.findall(r"C\d+", refs or ""))
    r = await self.sh(f"cd {shlex.quote(self.rd)} && CALC_MAX_LINES={CFG['calc_max_lines']} "
                      f"python3 calc_runner.py calculations.md "
                      f"calc_results.json {shlex.quote(self.workdir)} {shlex.quote(refs)}", 600)
    ok = re.search(r"(\d+)/(\d+) calculations ok(?: \((\d+) cached\))?", r["output"])
    self.emit("calc_run", refs=refs or "all", ok=int(ok.group(1)) if ok else None,
              total=int(ok.group(2)) if ok else None,
              cached=int(ok.group(3)) if ok and ok.group(3) else None)
    return f"exit code {r['exit_code']}\n{r['output']}"

  def research_tools(self):
    t = agent.tool
    return [
        t("read_summaries", "Read summaries.md: one summary per project file with its path. "
          "Must be the first call of every iteration."),
        t("write_decisions", "Write your decisions after reading the summaries (appended to "
          "results.md): the rubric items you work on, the project files you will open and why, "
          "the plan. Required before any other tool. Call it again to add more files (name each "
          "file and what you need from it): only files named here can be opened.", text="string"),
        t("bash", "Run a bash command (120 s limit) in the task container.", command="string"),
        t("read_file", "Read a text file.", path="string"),
        t("write_file", "Create or overwrite a file (calculations.md, lib/*.py helpers, "
          "deliverables). No standalone .py scripts outside lib/.",
          path="string", content="string"),
        t("edit_file", "Replace one exact, unique piece of text in a file.",
          path="string", old="string", new="string"),
        t("run_calculations", "Run calculations.md in dependency order, each block in its own "
          "process. Unchanged blocks reuse their cached result (intermediate/C<n>.json). refs: "
          "'' for all, or e.g. 'C4, C7' to force those and their dependents again. Returns one "
          f"line per C ref with its result. A block has at most {CFG['calc_max_lines']} code "
          "lines (longer ones are refused): split bigger setups into several blocks, one "
          "verifiable result each, with shared code in lib/*.py modules.", refs="string"),
        t("add_insight", "Append one insight to results.md (append-only). refs: the C refs it rests "
          "on, e.g. 'C3, C5'.", text="string", refs="string"),
        t("show_diff", "git diff of calculations.md and deliverables against the best state."),
    ]

  async def write_results(self):
    await self.s.write_file(f"{self.rd}/results.md", self.results_log)

  async def append_results(self, block):
    self.results_log = self.results_log.rstrip("\n") + "\n\n" + block.strip() + "\n"
    await self.write_results()

  async def add_insight(self, text, refs):
    self.insight_n += 1
    iid = f"I{self.insight_n}"
    mins = (time.monotonic() - self.t0) / 60
    refs = ", ".join(re.findall(r"C\d+", refs or "")) or "-"
    await self.append_results(f"### {iid} · iteration {self.context.get('iteration')} · "
                              f"t={mins:.0f} min · refs {refs}\n{text.strip()}")
    self.iter_insights.append(iid)
    self.emit("insight", id=iid, refs=refs)
    return f"added {iid} to results.md"

  # -- state ----------------------------------------------------------------------
  async def deliverable_paths(self):
    rd, start = shlex.quote(self.rd), shlex.quote(f"{self.rd}/.start")
    roots = [self.workdir] + [p for p in instruction_paths(self.s.instruction)
                              if not p.startswith(self.workdir.rstrip("/") + "/")]
    found = set()
    for root in roots:
      r = await self.sh(f"find {shlex.quote(root)} -type f -newer {start} -size -4096k "
                        f"-not -path {rd}'/*' -not -path '*/.git/*' -not -path '*/__pycache__/*' "
                        f"2>/dev/null | head -300", 120)
      found.update(l for l in r.get("output", "").splitlines() if l.startswith("/"))
    return sorted(found)

  async def snapshot(self):
    """Copies the research files and the changed deliverables into the git work tree."""
    files = {}
    for name in ("calculations.md", "calc_results.json"):
      data = await self.cread(f"{self.rd}/{name}")
      if data is not None:
        files[name] = data
    current = await self.cread(f"{self.rd}/results.md")
    if current is None or not current.decode("utf-8", "replace").startswith(self.results_log.rstrip("\n")):
      await self.write_results()  # append-only: changes outside add_insight are undone
      self.emit("results_restored")
    files["results.md"] = self.results_log
    keep = set()
    for path in await self.deliverable_paths():
      data = await self.cread(path)
      if data is not None and len(data) <= MAX_FILE:
        rel = "deliverables" + path
        files[rel] = data
        keep.add(rel)
    self.ws.remove_except("deliverables", keep)
    libs = await self.lib_files()
    self.ws.remove_except("lib", set(libs))
    files.update(libs)
    self.ws.write(files)
    return sorted(k[len("deliverables"):] for k in keep)

  async def lib_files(self):
    """{"lib/<name>.py": bytes} of the helper modules in <rd>/lib."""
    lib = f"{self.rd}/lib"
    r = await self.sh(f"find {shlex.quote(lib)} -maxdepth 1 -type f -name '*.py' 2>/dev/null", 60)
    out = {}
    for path in r.get("output", "").splitlines():
      if path.startswith(lib + "/"):
        data = await self.cread(path)
        if data is not None and len(data) <= MAX_FILE:
          out["lib/" + os.path.basename(path)] = data
    return out

  async def restore(self, ref):
    """Puts calculations and deliverables of `ref` back into the task container."""
    for name in ("calculations.md", "calc_results.json"):
      data = self.ws.read(name, ref)
      if data is not None:
        await self.s.write_file(f"{self.rd}/{name}", data)
    libs = set(self.ws.files(ref, "lib"))
    for rel in sorted(libs):
      await self.s.write_file(f"{self.rd}/{rel}", self.ws.read(rel, ref))
    stale = [f"{self.rd}/{rel}" for rel in await self.lib_files() if rel not in libs]
    if stale:
      await self.sh("rm -f " + " ".join(shlex.quote(p) for p in stale))
    best = {f[len("deliverables"):] for f in self.ws.files(ref, "deliverables")}
    for path in sorted(best):
      await self.s.write_file(path, self.ws.read("deliverables" + path, ref))
    extra = [p for p in await self.deliverable_paths() if p not in best and p not in self.preexisting]
    if extra:
      await self.sh("rm -f " + " ".join(shlex.quote(p) for p in extra))
    await self.write_results()
    self.emit("restored", ref=ref[:10], deliverables=len(best), removed=len(extra))

  def calc_summary(self, ref="HEAD"):
    raw = self.ws.read("calc_results.json", ref)
    try:
      data = json.loads(raw or b"{}")
    except ValueError:
      return "(calc_results.json is not valid JSON)"
    if not data.get("calcs"):
      return "(no calculations run yet)"
    return agent.clip(calc_runner.summary(data, width=300), 12_000)

  # -- one iteration --------------------------------------------------------------
  async def research(self, k, seconds, cost_cap):
    self.phase("research", budget_sec=round(seconds), budget_usd=cost_cap)
    self.iter_insights = []
    self.iter_start, self.iter_seconds = time.monotonic(), max(1.0, seconds)
    self.iter_changes, self.cap_sent, self.finalizing = 0, set(), False
    self.gate = "summaries"  # read_summaries -> write_decisions -> open
    self.decision_n = 0
    self.access.new_iteration()  # files must be named again in this iteration's decisions
    deadline = time.monotonic() + seconds
    discarded = ""
    last = self.ws.git("for-each-ref", "--sort=-creatordate", "--count=1",
                       "--format=%(refname)", "refs/attempts/").stdout.strip()
    if last:
      d = self.ws.diff("HEAD", last, "--", "calculations.md")
      if d:
        discarded = ("\n## Last discarded attempt (diff of calculations.md against the best "
                     f"state; do not repeat it)\n{agent.clip(d, 6000)}\n")
    deliverables = [f[len("deliverables"):] for f in self.ws.files("HEAD", "deliverables")]
    user = prompts.RESEARCHER_USER.format(
        k=k, minutes=seconds / 60,
        cost=f" and ${cost_cap:.2f}" if self.ledger.known else "",
        task=self.s.instruction, rubric=self.rubric_text(),
        best="none yet" if self.best is None else f"{self.best:.3f}",
        deliverables=", ".join(deliverables) or "none yet",
        calc_summary=self.calc_summary(), results_tail=self.results_log[-6000:],
        discarded=discarded)
    nudges = [0]

    async def keep_going():
      rest = deadline - time.monotonic()
      if self.finalizing or self.in_finalize():
        miss = await self.missing()  # finalize: back to work until every deliverable exists
        if not miss or rest < 40 or nudges[0] >= 6:
          return None
        nudges[0] += 1
        self.emit("keep_going", minutes_left=round(rest / 60, 1), missing=miss)
        return prompts.FINALIZE.format(minutes=f"{self.finalize_sec() / 60:.0f}",
                                       missing=", ".join(miss))
      if rest < 180 or nudges[0] >= 3:
        return None
      nudges[0] += 1
      self.emit("keep_going", minutes_left=round(rest / 60, 1))
      return prompts.KEEP_GOING.format(minutes=rest / 60)

    text = await agent.run_agent(
        self, "researcher", prompts.RESEARCHER_SYSTEM.format(
            workdir=self.workdir, rd=self.rd, finalize_min=f"{self.finalize_sec(seconds) / 60:.0f}",
            max_lines=CFG["calc_max_lines"]),
        user, self.research_tools(), self.research_tool, deadline, cost_cap, wrap_sec=30,
        keep_going=keep_going)
    await self.placeholders()
    return text

  async def evaluate(self, k, deliverables):
    self.phase("evaluate")
    sizes = []
    for p in deliverables:
      data = (self.ws.path / ("deliverables" + p))
      sizes.append(f"{p} ({data.stat().st_size if data.exists() else '?'})")
    new = [b for b in re.split(r"\n(?=### )", self.results_log)
           if re.match(r"### (I\d+) ", b) and re.match(r"### (I\d+) ", b).group(1) in self.iter_insights]
    calcs = (self.ws.path / "calculations.md").read_text(errors="replace")
    user = prompts.EVALUATOR_USER.format(
        task=self.s.instruction, rubric=self.rubric_text(),
        k=k,
        deliverables=", ".join(sizes) or "none", rd=self.rd,
        diffstat=agent.clip(self.ws.diff("--stat", "HEAD"), 3000) or "nothing",
        calculations=agent.clip(calcs, 20_000), calc_summary=self.calc_summary_worktree(),
        insights="\n\n".join(new) or "(none)", check_code=await self.saved_check_code())
    tools = [agent.tool("bash", "Run a bash command (120 s limit); do not change files.",
                        command="string"),
             agent.tool("read_file", "Read a text file.", path="string")]
    if self.check_ids():
      tools.append(agent.tool(
          "write_check", "Save the Python code that recomputes one check item from the "
          "deliverables (sets result = {\"value\": number, \"limit\": number, \"sense\": \"<=\" "
          "or \">=\" or \"==\"}) and run it; returns the verdict. Call again to fix it.",
          id="string", code="string"))

    t_eval = time.monotonic()
    seconds = min(self.eval_sec, max(30, self.left() - self.reserve_sec / 2))
    nudges = [0]

    async def execute(name, args):
      if name == "write_check":
        try:
          return await self.write_check(str(args["id"]), str(args["code"]))
        except KeyError as exc:
          return f"error: missing argument {exc}"
      result = await self.basic_tool(name, args)
      if (time.monotonic() - t_eval) / seconds >= 0.3:  # inspecting, checks still unsaved
        miss = await self.missing_checks()
        if miss:
          result += "\n" + prompts.CHECKS_FIRST.format(ids=", ".join(miss))
      return result

    async def keep_going():  # stopped with unsaved checks: back to write_check
      rest = t_eval + seconds - time.monotonic()
      miss = await self.missing_checks()
      if not miss or rest < 45 or nudges[0] >= 4:
        return None
      nudges[0] += 1
      self.emit("checks_missing", ids=miss, seconds_left=round(rest))
      return prompts.CHECKS_FIRST.format(ids=", ".join(miss))

    text = await agent.run_agent(
        self, "evaluator", prompts.EVALUATOR_SYSTEM.format(workdir=self.workdir), user, tools,
        execute, t_eval + seconds, keep_going=keep_going if self.check_ids() else None)
    data = parse_json(text) or {}
    scores = data.get("scores") if isinstance(data.get("scores"), dict) else {}
    data["parsed"] = bool(scores)
    found = await self.verify_evidence(data.get("evidence"), deliverables)
    scores, data["unsupported"] = apply_evidence(self.rubric, scores, found)
    data["evidence_found"] = found
    checks = await self.run_checks(data.get("checks") if isinstance(data.get("checks"), dict) else {})
    data.pop("checks", None)
    (data["val_score"], data["mean_score"], data["failed_checks"], data["gate"],
     data["objective"]) = val_score(self.rubric, scores, checks, CFG["gate_weight"], CFG["gate_tau"])
    data["checks"] = checks
    data["scores"] = scores
    return data

  async def verify_evidence(self, evidence, deliverables):
    """{id: {"verified", "total", "missing"}}: the evaluator's quotes searched in the
    deliverables' text (evidence.py in the task container, zip members included)."""
    if not isinstance(evidence, dict) or not evidence:
      return {}
    d = f"{self.rd}/checks"
    await self.s.write_file(f"{d}/evidence_in.json", json.dumps(
        {"files": deliverables, "evidence": evidence}, ensure_ascii=False))
    r = await self.sh(f"cd {shlex.quote(self.rd)} && python3 evidence.py checks/evidence_in.json "
                      "checks/evidence_out.json", 300)
    try:
      found = json.loads((await self.cread(f"{d}/evidence_out.json") or b"{}").decode())
    except ValueError:
      found = {}
    self.emit("evidence", exit_code=r.get("exit_code"),
              found={k: f"{v.get('verified', 0)}/{v.get('total', 0)}" for k, v in found.items()})
    return found

  def check_ids(self):
    return [i["id"] for i in self.rubric if i.get("kind") in GATED]

  def kind_of(self, rid):
    return next((i.get("kind") for i in self.rubric if i["id"] == rid), "")

  def check_path(self, rid):
    return f"{self.rd}/checks/{re.sub(r'[^A-Za-z0-9_-]', '_', rid)}.py"

  async def missing_checks(self):
    """Check/objective items without saved code (checks/<id>.py)."""
    out = []
    for rid in self.check_ids():
      if not await self.cread(self.check_path(rid)):
        out.append(rid)
    return out

  async def saved_check_code(self):
    parts = []
    for rid in self.check_ids():
      data = await self.cread(self.check_path(rid))
      if data:
        parts.append(f"### {rid}\n```python\n{data.decode('utf-8', 'replace')}\n```")
    return agent.clip("\n".join(parts), 12_000) if parts else "(none yet)"

  async def write_check(self, rid, code):
    """Evaluator tool: saves checks/<id>.py and runs it at once (verdict to fix it by)."""
    if rid not in self.check_ids():
      return f"error: {rid} is not a check item; check items: {', '.join(self.check_ids())}"
    await self.s.write_file(self.check_path(rid), code)
    v = (await self.execute_checks({rid: code}))[rid]
    if "error" in v:
      return f"saved {rid}; it FAILED to run: {v['error']}\nFix the code and call write_check again."
    if self.kind_of(rid) == "objective":
      return (f"saved {rid} (objective): value {v['value']:g}, target {v['target']:g} "
              f"({v['sense']}) -> factor {v['o']:.3f}")
    return (f"saved {rid}: value {v['value']:g} {v['sense']} limit {v['limit']:g} -> "
            f"{'PASS' if v['pass'] else 'FAIL'} (margin {v['margin']:+.3f})")

  async def execute_checks(self, codes):
    """{id: code} -> {id: verdict}; each code runs in its own process (calc_runner)."""
    out, blocks, refs = {}, [], {}
    for rid, code in codes.items():
      ref = f"C{len(refs) + 1}"
      refs[ref] = rid
      blocks.append(f"## {ref}: check {rid}\ndepends: -\ntimeout: 60\n```python\n{code}\n```\n")
    if not blocks:
      return out
    d = f"{self.rd}/checks"
    await self.s.write_file(f"{d}/checks.md", "\n".join(blocks))
    await self.sh(f"cd {shlex.quote(self.rd)} && python3 calc_runner.py checks/checks.md "
                  f"checks/check_results.json {shlex.quote(self.workdir)} "
                  f"{','.join(refs)}", 60 * len(blocks) + 60)  # all forced: no stale cache
    try:
      data = json.loads((await self.cread(f"{d}/check_results.json") or b"{}").decode())
    except ValueError:
      data = {}
    for ref, rid in refs.items():
      r = data.get("calcs", {}).get(ref)
      if not r:
        out[rid] = {"pass": False, "error": "check did not run"}
      elif r["status"] != "ok":
        out[rid] = {"pass": False, "error": r.get("error", "failed")[:300]}
      else:
        out[rid] = (objective_verdict(r["result"]) if self.kind_of(rid) == "objective"
                    else check_verdict(r["result"]))
    return out

  async def run_checks(self, raw=None):
    """Runs every check item's code in its own process; pass/fail comes from the numbers it
    computes, not from the evaluator's opinion. The code is checks/<id>.py (write_check;
    kept across iterations, so later evaluations reuse it), else a "code" field in the JSON."""
    raw = raw or {}
    codes, out = {}, {}
    for rid in self.check_ids():
      data = await self.cread(self.check_path(rid))
      code = data.decode("utf-8", "replace") if data else None
      c = raw.get(rid)
      if not code and isinstance(c, dict) and isinstance(c.get("code"), str):
        code = c["code"]
      if code and code.strip():
        codes[rid] = code
      else:
        out[rid] = {"pass": False, "error": "no code to recompute it (write_check)"}
    out.update(await self.execute_checks(codes))
    out = {rid: out[rid] for rid in self.check_ids()}
    self.emit("checks", **{rid: {k: v for k, v in c.items() if k in ("value", "limit", "target", "pass",
                                                                       "margin", "o", "error")}
                           for rid, c in out.items()})
    return out

  def calc_summary_worktree(self):
    try:
      data = json.loads((self.ws.path / "calc_results.json").read_text() or "{}")
    except (OSError, ValueError):
      return "(no calc_results.json)"
    if not data.get("calcs"):
      return "(no calculations run)"
    return agent.clip(calc_runner.summary(data, width=300), 12_000)

  async def decide(self, k, ev):
    self.phase("decide")
    val = ev["val_score"]
    present = ev.get("present", 0)
    better = keep_decision(ev["parsed"], val, present, self.best, self.best_present, CFG["keep_eps"])
    before = "none" if self.best is None else f"{self.best:.3f}"
    verdicts = ev.get("insights") if isinstance(ev.get("insights"), dict) else {}
    reasons = ev.get("insight_reasons") if isinstance(ev.get("insight_reasons"), dict) else {}
    lines = [f"- {iid} {str(verdicts.get(iid, 'unjudged')).lower()}: {reasons.get(iid, '')}".rstrip(": ")
             for iid in self.iter_insights]
    notes = ev.get("notes") if isinstance(ev.get("notes"), dict) else {}
    scores = ev.get("scores") if ev["parsed"] else {}
    weak = sorted((score01(scores.get(i["id"], 0)), i["id"]) for i in self.rubric)[:5]
    weak_txt = "; ".join(f"{rid} {s:.2f} {notes.get(rid, '')}".strip() for s, rid in weak)
    n_checks = sum(i.get("kind") == "check" for i in self.rubric)
    failed = ev.get("failed_checks", [])
    def margin_of(rid):
      m = (ev.get("checks") or {}).get(rid, {}).get("margin")
      return m if isinstance(m, (int, float)) else NO_CODE_MARGIN
    detail = "; ".join(f"{rid} ({json.dumps(ev['checks'].get(rid, notes.get(rid, '')), ensure_ascii=False)})"
                       for rid in sorted(failed, key=margin_of))
    checks_txt = (f"\nChecks (hard limits, gate {CFG['gate_weight']:.0%} of the score): "
                  f"{n_checks - len(failed)}/{n_checks} pass" + (f"; FAILED, worst first: {detail}" if failed else "")
                  if n_checks else "")
    obj = [i["id"] for i in self.rubric if i.get("kind") == "objective"]
    if obj:
      checks_txt += f"\nObjective {obj[0]}: {json.dumps((ev.get('checks') or {}).get(obj[0], {}), ensure_ascii=False)}"
    checks_txt += (f"\nScore parts: S {ev.get('mean_score', 0):.3f}, gate G {ev.get('gate', 1):.3f}, "
                   f"objective O {ev.get('objective', 1):.3f}; val = {1 - CFG['gate_weight']:.1f} S + "
                   f"{CFG['gate_weight']:.1f} S G O")
    if ev.get("unsupported"):
      checks_txt += ("\nScored 0 for lack of evidence (no quote found in the deliverables): "
                     + ", ".join(ev["unsupported"]))
    unscored = "" if ev["parsed"] else " (evaluation unreadable: kept only if no best yet or more deliverables)"
    block = (f"### E{k} · evaluation of iteration {k} · val_score {val:.3f}{unscored} (best before {before}) "
             f"→ {'KEPT' if better else 'DISCARDED'}\n" + "\n".join(lines) +
             f"{checks_txt}\nWeakest items: {weak_txt}\nFeedback: {ev.get('feedback', '')}")
    await self.append_results(block)
    self.ws.write({"results.md": self.results_log})
    sha = self.ws.commit(f"iteration {k}: val_score {val:.4f} ({'keep' if better else 'discard'})")
    self.ws.update_ref(f"refs/attempts/{k}", sha)
    if better:
      self.best, self.best_eval, self.best_present = val, ev, present
      self.ws.tag("best")
      self.s.final_message = self.final_message()
    else:  # back to the best state; results.md keeps the whole path
      self.ws.reset_hard("best" if self.best is not None else "eval/v1")
      self.ws.write({"results.md": self.results_log})
      self.ws.commit(f"iteration {k} discarded; results.md log kept")
      self.ws.tag("best")
      await self.restore("HEAD")
    self.emit("eval", iteration=k, val_score=round(val, 4), best=round(self.best or 0, 4),
              mean_score=round(ev.get("mean_score", val), 4), failed_checks=ev.get("failed_checks", []),
              gate=round(ev.get("gate", 1.0), 4), objective=round(ev.get("objective", 1.0), 4),
              unsupported=ev.get("unsupported", []),
              kept=better, parsed=ev["parsed"], insights=len(self.iter_insights),
              cost_total_usd=self.ledger.total())
    return better

  def final_message(self):
    ev = self.best_eval or {}
    kept = [b for b in re.split(r"\n(?=### )", self.results_log) if b.startswith("### I")]
    deliverables = [f[len("deliverables"):] for f in self.ws.files("best", "deliverables")]
    return (f"Deliverables: {', '.join(deliverables) or 'none'}\n"
            f"Internal val_score: {self.best:.3f}\n\nOpen points: {ev.get('feedback', '')}\n\n"
            "Latest insights:\n" + "\n\n".join(kept[-5:]))

  # -- main loop ----------------------------------------------------------------
  async def solve(self):
    await self.setup()
    await self.survey()
    await self.make_rubric()
    secs, cost, flat = CFG["start_sec"], CFG["start_cost"], 0
    for k in range(1, CFG["max_iters"] + 1):
      self.context["iteration"] = k
      room = self.left() - self.reserve_sec - self.eval_sec
      # a further iteration must fit at the measured model speed; the first always runs
      # (kit smoke: a 145 s rubric call blocked the only iteration and nothing was written)
      need = 120 + (3 * self.slowest_call if k > 1 else 0)
      if room < need:
        self.emit("stop", reason="no room for another iteration", room_sec=round(room),
                  need_sec=round(need))
        break
      if self.ledger.known and self.ledger.total() >= CFG["max_cost"]:
        self.emit("stop", reason="max_cost")
        break
      seconds = min(secs, room)
      cap = min(cost, CFG["max_cost"] - self.ledger.total()) if self.ledger.known else None
      self.emit("budget", iteration=k, budget_sec=round(seconds), budget_usd=cap)
      await self.research(k, seconds, cap)
      deliverables = await self.snapshot()
      present = len(self.expected) - len(await self.missing())
      ev = await self.evaluate(k, deliverables)
      ev["present"] = present
      better = await self.decide(k, ev)
      flat = 0 if better else flat + 1
      if flat >= CFG["plateau"]:
        secs, cost, flat = secs * CFG["growth"], cost * CFG["growth"], 0
        self.emit("budget_increase", next_sec=round(secs), next_usd=round(cost, 2))
    self.context.pop("iteration", None)
    self.phase("publish")
    if self.best is not None:
      await self.restore("best")
      self.s.final_message = self.final_message()
    self.emit("run_end", best=self.best, cost_total_usd=self.ledger.total(),
              tokens=self.ledger.tokens, workspace=str(self.ws.path))
    return self.s.final_message


async def solve(session):
  return await AutoResearch(session).solve()


if __name__ == "__main__":
  taskbridge.run(solve)
