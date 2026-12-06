"""claude-code: Claude Code's harness architecture, rebuilt on basic's loop.

One agent loop (run_agent) serves the main agent and its subagents:
- Claude Code's tools (tools.py): Bash with a persistent working directory, Read with line
  numbers and document extraction, Write/Edit with read-before-write and change detection,
  Glob, Grep, TodoWrite; plus Task, which runs a subagent (its own context, own tools, only its
  final report comes back). Read-only calls in one turn, and Task calls, run in parallel.
- <system-reminder> text appended to tool results: the todo list, a nudge to plan, time left.
- Auto-compaction: above COMPACT_AT_TOKENS prompt tokens the conversation is replaced by a
  structured summary plus the todo list and the recently read files.
- basic's robustness: retries with backoff, context-full trimming, cut-off replies continued,
  a wrap-up before the time limit, usage reporting, Gemini thought signatures kept.
"""

import asyncio
import datetime
import json
import os
import pathlib
import re
import shlex
import time

import openai
import taskbridge

import prompts
import tools as T

HERE = pathlib.Path(__file__).resolve().parent
MODEL = os.environ["MODEL_NAME"]
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high")
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
COMPACT_AT_TOKENS = int(os.environ.get("COMPACT_AT_TOKENS", "160000"))
SUBAGENT_SEC = int(os.environ.get("SUBAGENT_SEC", "900"))  # longest a subagent may run
WRAP_UP_SEC = 240  # main agent: ask for the summary this long before the time limit
SUB_WRAP_SEC = 60
TODO_EVERY = 8  # turns without TodoWrite before the list is shown again
RETRY_WAITS = (5, 15, 30, 60, 120)
MAX_NUDGES = 3
CUT_KEEP = 1000
CONTEXT_FULL = re.compile(r"context.?(length|window)|prompt is too long|maximum prompt length"
                          r"|exceed[^.]{0,40}(token|context)", re.I)
CACHE_MARK = "claude" in MODEL.lower()

client = openai.AsyncOpenAI(max_retries=5, timeout=1800)
# list prices per token (in, cached in, out) for the monitoring line CC_COST; Gemini 3.8 Flash
PRICES = tuple(float(x) for x in os.environ.get("CC_PRICES", "7.5e-7,7.5e-8,3.75e-6").split(","))
LEDGER = {"usd": 0.0, "calls": 0}

TASK_SCHEMA = T.schema("Task", prompts.TASK_SCHEMA_DESC, ["description", "prompt", "subagent_type"],
                       description=T.S, prompt=T.S, subagent_type=T.S)
SUBAGENT_TOOLS = {"explore": ["Read", "Glob", "Grep", "Bash"],
                  "general": ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "TodoWrite",
                              "Scenarios"]}
MAIN_TOOLS = ["Bash", "Read", "Write", "Edit", "Glob", "Grep", "TodoWrite", "Task", "Scenarios"]

# finish gate: before the main agent may end, it checks the deliverables against every literal
# requirement and writes the checklist; open items send it back (at most GATE_ROUNDS times)
INSPECT = "/tmp/claude-code/inspect_deliverables.py"
REQ_FILE = "/tmp/claude-code/requirements.md"
LEDGER_MD = "/tmp/claude-code/ledger.md"  # requirements applied, kept by the agent (system prompt)
GATE_ROUNDS = int(os.environ.get("GATE_ROUNDS", "2"))
GATE_AT_SEC = int(os.environ.get("GATE_AT_SEC", "900"))  # reminder this long before the end
GATE_MIN_SEC = 180  # no gate round when less time than this is left before the wrap-up
# cost stop rule (list prices, all agents together; 0 = off): at SOFT the main agent is told to
# finish (with the requirements check if not done yet); at HARD every agent wraps up at once
SOFT_USD = float(os.environ.get("CC_SOFT_USD") or 0)
HARD_USD = float(os.environ.get("CC_HARD_USD") or 0)
# tail stop: once the deliverables exist and the checklist and Scenarios are clean ("ready"),
# the agent gets a finish proposal and the deliverables are snapshotted; afterwards a plateau
# (deliverables unchanged for PLATEAU_TURNS turns) or the polish budget (POLISH_FRAC of the cost
# at ready, at least POLISH_MIN_USD) forces the wrap-up; a worse final state restores the snapshot
TAIL_EVERY = 3  # turns between checks of the deliverables
PLATEAU_TURNS = int(os.environ.get("PLATEAU_TURNS", "8"))
POLISH_FRAC = float(os.environ.get("POLISH_FRAC", "0.25"))
POLISH_MIN_USD = 0.25
SNAP_DIR = "/tmp/claude-code/snapshots"
# deliverables first: no deliverable files yet after FIRST_USD (list price) or FIRST_SEC -> the
# agent is told to write a complete first version now; again, more firmly, at twice either
FIRST_USD = float(os.environ.get("FIRST_USD", "0.8"))
FIRST_SEC = float(os.environ.get("FIRST_SEC", "1500"))
OUT_NAMES = ("output", "outputs", "deliverables", "submission", "out")
PATHS = re.compile(r"(?<![\w])(/?(?:[\w.\-]+/)+[\w.\-]*)")
OPEN_ITEM = re.compile(r"^\s*[-*]\s*\[\s\]\s*(.+)$", re.M)
DONE_ITEM = re.compile(r"^\s*[-*]\s*\[[xX]\]", re.M)


def deliverable_dirs(instruction, workdir):
  """Folders the task names for its deliverables (an output/ or deliverables/ folder)."""
  dirs = []
  for p in PATHS.findall(instruction or ""):
    parts = p.rstrip("/").split("/")
    for n, part in enumerate(parts):
      if part.lower() in OUT_NAMES and (n < len(parts) - 1 or p.endswith("/") or "." not in part):
        d = "/".join(parts[:n + 1])
        d = d if d.startswith("/") else os.path.normpath(os.path.join(workdir or "/", d))
        if d not in dirs and not any(d.startswith(x + "/") for x in dirs):
          dirs.append(d)
        break
  return dirs[:4]


def marked(messages):
  """For Claude: a copy with cache_control on the system prompt and the newest message."""
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {**m, "content": [{"type": "text", "text": content,
                                  "cache_control": {"type": "ephemeral"}}]}
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


def shorten(messages):
  long = [n for n, m in enumerate(messages)
          if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP]
  for n in long[:max(1, len(long) // 2)]:
    messages[n]["content"] = messages[n]["content"][:CUT_KEEP] + "\n[... cut to save context]"
  return bool(long)


class Agent:
  """One conversation: the main agent (depth 0) or a subagent (depth 1)."""

  def __init__(self, session, system, user, names, deadline, label="main", wrap_sec=WRAP_UP_SEC):
    self.s = session
    self.tools = T.Tools(session)
    self.names = names
    self.schemas = [TASK_SCHEMA if n == "Task" else T.SCHEMAS[n] for n in names]
    self.messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    self.instruction = user
    self.deadline = deadline  # time.monotonic() value or None
    self.label = label
    self.wrap_sec = wrap_sec
    self.turn = 0
    self.todo_turn = 0  # turn of the last TodoWrite
    self.todo_nudged = False
    self.final = ""
    self.gated = False  # the checklist instructions have been given
    self.gate_rounds = 0  # times sent back for a missing or open checklist
    self.gate_reminded = False
    self.budget_warned = False
    self.deliv = []  # deliverable folders (main agent; set by solve)
    self.fp, self.fp_turn = None, 0  # deliverables fingerprint and the turn it last changed
    self.ready = None  # {"turn", "usd", "fp", "snap"} once ready to finish
    self.settled_nudged = False
    self.stop_reason = ""
    self.started = time.monotonic()
    self.first_nudges = 0  # deliverables-first reminders given

  def left(self):
    return None if self.deadline is None else self.deadline - time.monotonic()

  async def log(self, text):
    await self.s.log(f"[{self.label}] {text}")

  async def call(self, messages, tool_choice, timeout):
    return await asyncio.wait_for(client.chat.completions.create(
        model=MODEL, messages=marked(messages), tools=self.schemas, tool_choice=tool_choice,
        reasoning_effort=EFFORT, max_completion_tokens=MAX_OUTPUT_TOKENS), timeout)

  async def book(self, reply):
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      cache = getattr(details, "cached_tokens", 0) or 0
      await self.s.usage(MODEL, reply.usage.prompt_tokens, reply.usage.completion_tokens, cache)
      LEDGER["usd"] += ((reply.usage.prompt_tokens - cache) * PRICES[0] + cache * PRICES[1]
                        + reply.usage.completion_tokens * PRICES[2])
      LEDGER["calls"] += 1
      print("CC_COST " + json.dumps({"label": self.label, "calls": LEDGER["calls"],
                                     "cost_total_usd": round(LEDGER["usd"], 4)}), flush=True)

  # -- tools ----------------------------------------------------------------------
  async def run_call(self, call):
    fn = call["function"]
    args, err = T.parse_args(fn)
    await self.log(f"{fn['name']} {fn['arguments'][:200]}")
    if err:
      return err
    if fn["name"] not in self.names:
      return f"<tool_use_error>No such tool: {fn['name']}</tool_use_error>"
    if fn["name"] == "Task":
      return await self.task(**{k: args.get(k, "") for k in ("description", "prompt", "subagent_type")})
    if fn["name"] == "TodoWrite":
      self.todo_turn = self.turn
    return await self.tools.run(fn["name"], args)

  async def run_calls(self, calls):
    """Results in call order; consecutive read-only calls and Task calls run concurrently."""
    results, batch = [], []

    async def flush():
      if batch:
        results.extend(await asyncio.gather(*[self.run_call(c) for c in batch]))
        batch.clear()

    for c in calls:
      if c["function"]["name"] in T.READ_ONLY | {"Task"}:
        batch.append(c)
      else:
        await flush()
        results.append(await self.run_call(c))
    await flush()
    return results

  async def task(self, description, prompt, subagent_type):
    kind = subagent_type if subagent_type in SUBAGENT_TOOLS else "general"
    left = self.left()
    budget = SUBAGENT_SEC if left is None else min(SUBAGENT_SEC, left - self.wrap_sec - 30)
    if budget < 60:
      return "<tool_use_error>Not enough time left for a subagent; do it yourself.</tool_use_error>"
    sub = Agent(self.s, prompts.SUBAGENT[kind].format(workdir=self.tools.cwd), prompt,
                SUBAGENT_TOOLS[kind], time.monotonic() + budget,
                label=f"{self.label}>{kind}:{description[:30]}", wrap_sec=SUB_WRAP_SEC)
    sub.tools.cwd = self.tools.cwd
    await self.log(f"Task start ({kind}, {budget:.0f} s): {description}")
    report = await sub.run()
    await self.log(f"Task done: {description} ({len(report)} chars)")
    return report or "(the subagent returned no report)"

  # -- reminders and compaction ------------------------------------------------------
  def reminders(self):
    out = []
    todo_capable = "TodoWrite" in self.names
    if todo_capable and self.tools.todos and self.turn - self.todo_turn >= TODO_EVERY:
      out.append(prompts.TODO_REMINDER.format(todos=self.tools.todo_text()))
      self.todo_turn = self.turn  # shown; count again from here
    if todo_capable and not self.tools.todos and self.turn >= 3 and not self.todo_nudged \
        and self.label == "main":
      out.append(prompts.TODO_EMPTY)
      self.todo_nudged = True
    left = self.left()
    if self.label == "main" and SOFT_USD and LEDGER["usd"] >= SOFT_USD and not self.budget_warned:
      self.budget_warned = True
      gate = "" if (self.gated or self.gate_reminded) else self.gate_prompt()
      self.gate_reminded = True
      out.append(prompts.BUDGET_REMINDER.format(usd=LEDGER["usd"], gate=gate))
      return "\n".join(out)
    if (self.label == "main" and not self.gate_reminded and not self.gated and left is not None
        and left < GATE_AT_SEC):
      self.gate_reminded = True
      out.append(prompts.GATE_REMINDER.format(minutes=int(left // 60), gate=self.gate_prompt()))
    elif left is not None:
      out.append(prompts.TIME_REMINDER.format(minutes=int(left // 60)))
    return "\n".join(out)

  # -- finish gate -------------------------------------------------------------------
  def gate_prompt(self):
    text = prompts.FINISH_GATE.format(inspect=INSPECT, req_file=REQ_FILE, ledger=LEDGER_MD)
    docs = T.documents_text(exclude=self.deliv)
    return text + (prompts.GATE_DOCUMENTS.format(docs=docs) if docs else "")

  async def checklist(self):
    try:
      return (await self.s.read_file(REQ_FILE)).decode("utf-8", "replace")
    except (taskbridge.TaskError, OSError):
      return None

  async def gate(self):
    """None lets the main agent finish; otherwise the message that sends it back to work.

    The first attempt to finish gets the checklist instructions (unless the time reminder
    already gave them); after that, up to GATE_ROUNDS rounds for a missing or open checklist."""
    left = self.left()
    if self.label != "main" or (left is not None and left < self.wrap_sec + GATE_MIN_SEC):
      return None
    if not self.gated and not self.gate_reminded:
      self.gated = True
      await self.log("finish gate: requirements check asked for")
      view, _ = await self.inspect_deliverables()
      return self.gate_prompt() + (prompts.GATE_INSPECTION.format(view=T.clip(view, 6000))
                                   if view else "")
    self.gated = True
    text = await self.checklist()
    open_items = OPEN_ITEM.findall(text or "")
    done = len(DONE_ITEM.findall(text or ""))
    open_items += await self.scenario_problems()
    view, warnings = await self.inspect_deliverables()
    open_items += [f"Deliverables: {w.replace('WARNING', '').strip(' :')}" for w in warnings]
    if done and not open_items:
      await self.log(f"finish gate passed ({done} requirements checked)")
      return None
    if self.gate_rounds >= GATE_ROUNDS:
      await self.log(f"finish gate: giving up after {self.gate_rounds} rounds "
                     f"({len(open_items)} open)")
      return None
    self.gate_rounds += 1
    items = "\n".join(f"- [ ] {i.strip()[:300]}" for i in open_items[:30])
    if view:
      items += prompts.GATE_INSPECTION.format(view=T.clip(view, 6000))
    if not done and not OPEN_ITEM.findall(text or ""):
      problem = "does not exist or has no checklist items"
      items = self.gate_prompt() + ("\n" + items if items else "")
    else:
      problem = f"and the harness's checks leave {len(open_items)} open item(s)"
    await self.log(f"finish gate: {problem}")
    return prompts.GATE_OPEN.format(req_file=REQ_FILE, problem=problem, inspect=INSPECT,
                                    items=items)

  async def inspect_deliverables(self):
    """(inspector output, its WARNING lines) for the files in the deliverable folders."""
    if not self.deliv:
      return "", []
    dirs = " ".join(shlex.quote(d) for d in self.deliv)
    r = await self.tools.sh(f"find {dirs} -type f ! -name .keep -print0 2>/dev/null | "
                            f"xargs -0 -r python3 {INSPECT}", 180)
    text = (r.get("output") or "").strip()
    warnings = [l.strip() for l in text.splitlines() if "WARNING" in l]
    return text, warnings

  async def scenario_problems(self):
    """Open items from the Scenarios folder, if the agent set one up."""
    r = await self.tools.sh(f"test -f {T.SCENARIO_DIR}/spec.json && python3 {T.SCENARIOS} status "
                            f"{T.SCENARIO_DIR} --json", 120)
    try:
      st = json.loads((r.get("output") or "").strip().splitlines()[-1])
    except (ValueError, IndexError):
      return []
    return [f"Scenarios: {p}" for p in st.get("problems", [])]

  # -- tail stop ---------------------------------------------------------------------
  async def fingerprint(self):
    """(hash of paths, sizes and mtimes, number of files) of the deliverable folders."""
    dirs = " ".join(shlex.quote(d) for d in self.deliv)
    r = await self.tools.sh(f"find {dirs} -type f ! -name .keep -printf '%p %s %T@\\n' 2>/dev/null "
                            f"| sort | md5sum | cut -c1-12; "
                            f"find {dirs} -type f ! -name .keep 2>/dev/null | wc -l", 60)
    lines = (r.get("output") or "").strip().splitlines()
    try:
      return lines[-2], int(lines[-1])
    except (IndexError, ValueError):
      return None, 0

  async def ready_now(self):
    text = await self.checklist()
    if not text or OPEN_ITEM.search(text) or not DONE_ITEM.search(text):
      return False
    return not await self.scenario_problems()

  async def snapshot(self):
    path = f"{SNAP_DIR}/{self.turn:04d}.tar"
    rel = " ".join(shlex.quote(d.lstrip("/")) for d in self.deliv)
    r = await self.tools.sh(f"mkdir -p {SNAP_DIR} && for d in {rel}; do [ -e \"/$d\" ] && echo \"$d\"; "
                            f"done | tar -C / -cf {path} -T -", 120)
    return path if r.get("exit_code") == 0 else None

  async def tail(self):
    """Reminder text, or sets stop_reason; called after tool results (main agent)."""
    if self.label != "main" or not self.deliv or self.turn % TAIL_EVERY:
      return ""
    fp, count = await self.fingerprint()
    if fp != self.fp:
      self.fp, self.fp_turn = fp, self.turn
    if not count:
      return await self.first_draft()
    if self.ready is None:
      if await self.ready_now():
        snap = await self.snapshot()
        self.ready = {"turn": self.turn, "usd": LEDGER["usd"], "fp": fp, "snap": snap}
        await self.log(f"tail: ready at ${LEDGER['usd']:.2f} (snapshot {snap}); finish proposal")
        return prompts.FINISH_PROPOSAL
      if (not self.settled_nudged and not self.gated and not self.gate_reminded
          and self.turn - self.fp_turn >= PLATEAU_TURNS // 2):
        self.settled_nudged = self.gate_reminded = True
        await self.log("tail: deliverables settled; requirements check asked for")
        return prompts.SETTLED_REMINDER.format(gate=self.gate_prompt())
      return ""
    if fp != self.ready["fp"] and await self.ready_now():  # still ready after changes: new copy
      self.ready.update(fp=fp, snap=await self.snapshot() or self.ready["snap"])
    spent = LEDGER["usd"] - self.ready["usd"]
    if self.turn - self.fp_turn >= PLATEAU_TURNS:
      self.stop_reason = f"no change to the deliverables in {self.turn - self.fp_turn} turns"
    elif spent > max(POLISH_MIN_USD, POLISH_FRAC * self.ready["usd"]):
      self.stop_reason = f"${spent:.2f} spent since they were ready"
    if self.stop_reason:
      await self.log(f"tail stop: {self.stop_reason}")
    return ""

  async def first_draft(self):
    """Reminder to write a complete first version when none exists after a share of the budget."""
    if self.first_nudges >= 2:
      return ""
    k = self.first_nudges + 1  # thresholds: 1x, then 2x
    spent, elapsed = LEDGER["usd"], time.monotonic() - self.started
    if (FIRST_USD and spent >= k * FIRST_USD) or (FIRST_SEC and elapsed >= k * FIRST_SEC):
      self.first_nudges = k
      await self.log(f"first draft: no deliverables after ${spent:.2f}, {elapsed / 60:.0f} min "
                     f"(reminder {k})")
      return prompts.FIRST_DRAFT[k - 1].format(usd=spent, minutes=int(elapsed // 60),
                                               dirs=", ".join(self.deliv))
    return ""

  async def finalize(self):
    """Restores the ready snapshot when the final deliverables are missing or no longer pass."""
    if not self.ready or not self.ready.get("snap"):
      return
    fp, count = await self.fingerprint()
    if fp == self.ready["fp"] or (count and await self.ready_now()):
      return
    r = await self.tools.sh(f"tar -C / -xf {shlex.quote(self.ready['snap'])}", 120)
    await self.log(f"tail: final deliverables {'missing' if not count else 'no longer pass'}; "
                   f"restored {self.ready['snap']} (exit {r.get('exit_code')})")

  # -- compaction -------------------------------------------------------------------
  async def compact(self):
    """Replaces the conversation with a structured summary (Claude Code's auto-compact)."""
    try:
      reply = await self.call(self.messages + [{"role": "user", "content": prompts.COMPACT}],
                              "none", max(60, (self.left() or 600) - self.wrap_sec))
    except (openai.APIError, asyncio.TimeoutError) as exc:
      await self.log(f"compaction failed ({str(exc)[:200]}); trimming tool results instead")
      shorten(self.messages)
      return
    await self.book(reply)
    summary = (reply.choices[0].message.content or "").strip()
    if not summary:
      shorten(self.messages)
      return
    extra = [f"Todo list:\n{self.tools.todo_text()}"]
    if self.tools.recent:
      extra.append(prompts.AFTER_COMPACT_FILES.format(files=", ".join(self.tools.recent)))
    if T.SCRIPTS:
      extra.append(prompts.AFTER_COMPACT_SCRIPTS.format(scripts=T.scripts_text()))
    before = len(self.messages)
    self.messages = [self.messages[0], {"role": "user", "content": (
        self.instruction + "\n\n" + prompts.CONTINUED.format(summary=summary) + "\n\n"
        + "\n".join(extra))}]
    await self.log(f"COMPACTED: {before} messages -> summary of {len(summary)} characters")

  # -- loop --------------------------------------------------------------------------
  async def run(self):
    nudges, head, waits = 0, "", iter(RETRY_WAITS)
    wrap_msg = {"role": "user", "content": prompts.WRAP_UP}
    stop_msg = None
    while True:
      left = self.left()
      broke = bool(HARD_USD) and LEDGER["usd"] >= HARD_USD
      wrap = broke or bool(self.stop_reason) or (left is not None and left < self.wrap_sec)
      if self.stop_reason and stop_msg is None:
        stop_msg = {"role": "user", "content": prompts.TAIL_STOP.format(reason=self.stop_reason)}
        self.messages.append(dict(stop_msg))
      if broke and not getattr(self, "broke_logged", False):
        self.broke_logged = True
        await self.log(f"cost stop: ${LEDGER['usd']:.2f} >= ${HARD_USD:.2f}; wrapping up")
      if wrap and self.messages[-1:] not in ([wrap_msg], [stop_msg]):
        self.messages.append(dict(wrap_msg))
      if left is not None and left < 5:
        return self.final
      try:
        reply = await self.call(self.messages, "none" if wrap else "auto",
                                None if left is None else (left if wrap else left - self.wrap_sec))
      except asyncio.TimeoutError:
        if wrap:
          return self.final
        continue
      except openai.APIError as exc:
        status = getattr(exc, "status_code", None)
        if status == 400 and CONTEXT_FULL.search(str(exc)):
          if shorten(self.messages):
            continue
          await self.compact()
          continue
        wait = next(waits, None)
        if wait is None or not (status is None or status in (408, 409, 429) or status >= 500):
          if self.label == "main":
            raise
          return self.final or f"(subagent stopped: {str(exc)[:200]})"
        await self.log(f"model call failed ({str(exc)[:200]}); again in {wait} s")
        await asyncio.sleep(min(wait, max(1, (self.left() or wait) - self.wrap_sec)))
        continue
      waits = iter(RETRY_WAITS)
      await self.book(reply)
      self.turn += 1
      prompt_tokens = getattr(reply.usage, "prompt_tokens", 0) or 0
      msg, cut = reply.choices[0].message, reply.choices[0].finish_reason == "length"
      text = head + (msg.content or "")
      if text:
        self.final = text
        if self.label == "main":
          self.s.final_message = text
      turn = msg.model_dump(exclude_none=True)  # keeps Gemini's thought signatures
      if wrap or not msg.tool_calls:
        turn.pop("tool_calls", None)
        if not wrap and msg.content and not cut:
          back = await self.gate()
          if back:
            self.messages.append(turn)
            self.messages.append({"role": "user", "content": back})
            continue
        if wrap or (msg.content and not cut) or nudges == MAX_NUDGES:
          return self.final
        nudges, head = nudges + 1, text
        if msg.content:
          self.messages.append(turn)
        self.messages.append({"role": "user", "content": (
            "Your reply was cut off; continue where it stopped." if cut
            else "Continue the task, and finish with your summary.")})
        continue
      nudges, head = 0, ""
      self.messages.append(turn)
      results = await self.run_calls(turn["tool_calls"])
      for call, content in zip(turn["tool_calls"], results):
        self.messages.append({"role": "tool", "tool_call_id": call["id"], "content": content})
      note = "\n".join(x for x in (self.reminders(), await self.tail()) if x)
      if note:
        self.messages[-1]["content"] += "\n" + note
      if prompt_tokens > COMPACT_AT_TOKENS:
        await self.compact()


async def solve(session):
  left = session.time_left()
  deadline = None if left is None else time.monotonic() + left
  note = ("" if left is None else
          f"Time limit: {left / 60:.0f} minutes from now; you get reminders of the time left.")
  system = prompts.SYSTEM.format(workdir=session.workdir or "/",
                                 date=datetime.date.today().isoformat(), time_note=note)
  agent = Agent(session, system, session.instruction, MAIN_TOOLS, deadline)
  await agent.tools.setup((HERE / "extract.py").read_bytes())
  await session.write_file(INSPECT, (HERE / "inspect_deliverables.py").read_bytes())
  await session.write_file(T.SCENARIOS, (HERE / "scenarios.py").read_bytes())
  agent.deliv = deliverable_dirs(session.instruction, session.workdir)
  await session.log(f"[main] deliverable folders: {agent.deliv}")
  final = await agent.run()
  await agent.finalize()
  session.final_message = final or session.final_message
  return session.final_message


if __name__ == "__main__":
  taskbridge.run(solve)
