"""Survey: every project file is read once and summarized into summaries.md.

Runs before the first iteration and is not time-boxed by the iteration budget
(only a safety limit against the task deadline). Per file: extract.py turns
it into text in the task container; text up to CHUNK characters is summarized
in one model call, longer text in parallel chunks that one more call merges
(map-reduce), so the whole file is read. A summary is held strictly smaller
than the file: at most limit(size) = min(MAX_SUMMARY, size // 2) characters,
cut if the model writes more.
"""

import asyncio
import shlex
import time

import agent

CHUNK = 60_000  # characters of extracted text per model call
MAX_SUMMARY = 6000  # characters per summary, for the largest files
CONCURRENCY = 6
SKIP_PARTS = ("/.git/", "/__pycache__/", "/node_modules/")

PROMPT = """Summarize one project file for an engineer who solves the task below and will \
decide from your summary whether to open the file again. At most {limit} characters, plain text. \
Say what the document is (title, issuer, revision, date, whether it is current or superseded), \
then the facts that matter for the task: parameters and values with units and where they are \
(sheet and cell, page, section, layer), rules, procedures, tables and their columns, conflicts \
with other documents. If the file does not matter for the task, say so in one line.

# Task (abridged)
{task}

# File {path} ({size} bytes){part}
{text}"""

MERGE = """These are summaries of consecutive parts of one file, {path} ({size} bytes). Merge \
them into one summary of at most {limit} characters with the same rules: what the document is, \
then the facts that matter for the task with their location.

# Task (abridged)
{task}

{parts}"""


def limit(size):
  """Characters a summary may have: strictly smaller than the file."""
  return max(1, min(MAX_SUMMARY, size // 2))


def fit(text, size):
  """Cuts a summary to limit(size) characters."""
  n = limit(size)
  text = (text or "").strip()
  return text if len(text) <= n else text[: max(0, n - 1)].rstrip() + "…"


def chunks(text, n=CHUNK):
  return [text[i:i + n] for i in range(0, len(text), n)] or [""]


class Survey:
  def __init__(self, rt, extract_script):
    self.rt = rt
    self.script = extract_script
    self.sem = asyncio.Semaphore(CONCURRENCY)

  async def ask(self, prompt, cap):
    async with self.sem:
      for attempt in range(3):
        try:
          r = await asyncio.wait_for(agent.client().chat.completions.create(
              model=self.rt.model, messages=[{"role": "user", "content": prompt}],
              reasoning_effort=getattr(self.rt, "effort", "high"),  # as the other roles
              max_completion_tokens=getattr(self.rt, "max_out", 32000)), 600)  # incl. reasoning; fit() cuts
          await self.rt.book("survey", r.usage)
          return r.choices[0].message.content or ""
        except Exception as exc:  # noqa: BLE001  retried, then reported in the summary
          err = exc
          await asyncio.sleep(5 * (attempt + 1))
      return f"(summary failed: {str(err)[:200]})"

  async def files(self):
    """(path, size) of every non-empty project file, sorted by path."""
    rd = shlex.quote(self.rt.rd)
    r = await self.rt.sh(f"find {shlex.quote(self.rt.workdir)} -type f -size +0 "
                         f"-not -path {rd}'/*' -printf '%s\\t%p\\n' 2>/dev/null | sort -k2", 120)
    out = []
    for line in r.get("output", "").splitlines():
      size, _, path = line.partition("\t")
      if path.startswith("/") and size.isdigit() and not any(s in path for s in SKIP_PARTS):
        out.append((path, int(size)))
    return out

  async def text_of(self, path, n):
    dest = f"{self.rt.rd}/extract/{n}.txt"
    await self.rt.sh(f"mkdir -p {shlex.quote(self.rt.rd)}/extract && python3 "
                     f"{shlex.quote(self.script)} {shlex.quote(path)} > {shlex.quote(dest)} 2>&1", 300)
    data = await self.rt.cread(dest)
    return (data or b"").decode("utf-8", "replace")

  async def summarize(self, n, path, size, task):
    t0 = time.monotonic()
    text = await self.text_of(path, n)
    parts = chunks(text)
    cap = limit(size)
    if len(parts) == 1:
      summary = await self.ask(PROMPT.format(limit=cap, task=task, path=path, size=size, part="",
                                             text=text), cap)
    else:  # map: each part in parallel, reduce: one merge call
      per = max(200, min(cap, 3000))
      sums = await asyncio.gather(*[
          self.ask(PROMPT.format(limit=per, task=task, path=path, size=size,
                                 part=f", part {i + 1} of {len(parts)}", text=p), per)
          for i, p in enumerate(parts)])
      joined = "\n\n".join(f"## part {i + 1}\n{fit(s, 2 * per)}" for i, s in enumerate(sums))
      summary = await self.ask(MERGE.format(path=path, size=size, limit=cap, task=task,
                                            parts=joined), cap)
    summary = fit(summary, size)
    self.rt.emit("summary", path=path, size=size, text_chars=len(text), parts=len(parts),
                 summary_chars=len(summary), seconds=round(time.monotonic() - t0, 1))
    return path, size, len(text), len(parts), summary

  async def run(self, deadline):
    """Returns the text of summaries.md. Files not done by `deadline` are listed as such."""
    files = await self.files()
    task = agent.clip(self.rt.s.instruction, 4000)
    jobs = [asyncio.create_task(self.summarize(n, p, s, task)) for n, (p, s) in enumerate(files)]
    done, pending = await asyncio.wait(jobs, timeout=max(30, deadline - time.monotonic())) if jobs else (set(), set())
    for j in pending:
      j.cancel()
    results = {j.result()[0]: j.result() for j in done if not j.exception()}
    blocks = ["# File summaries\n\nEvery project file, read once. Each summary is shorter than its "
              "file; open the file at its path when you need more than the summary."]
    for path, size in files:
      if path in results:
        _, _, chars, parts, summary = results[path]
        how = f"read in {parts} parts" if parts > 1 else "read in full"
        blocks.append(f"## {path}\n{size} bytes, {chars} characters of text, {how}\n{summary}")
      else:
        blocks.append(f"## {path}\n{size} bytes: NOT summarized (survey time limit); read it if needed")
    self.rt.emit("survey_end", files=len(files), summarized=len(results),
                 missing=len(files) - len(results))
    return "\n\n".join(blocks) + "\n"
