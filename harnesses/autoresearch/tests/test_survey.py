"""Survey: every file read once, map-reduce for long files, summaries smaller than the file."""

import asyncio
import pathlib
import subprocess
import sys
import time
import types

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import survey  # noqa: E402


class Rt:
  """The parts of the controller the survey uses, on local folders."""

  def __init__(self, workdir, rd, instruction="Compute the wind load."):
    self.workdir, self.rd, self.model = str(workdir), str(rd), "m"
    self.effort, self.max_out = "high", 32000
    self.s = types.SimpleNamespace(instruction=instruction)
    self.events, self.booked = [], 0

  async def sh(self, command, timeout=120):
    r = subprocess.run(["bash", "-c", command], capture_output=True, text=True, timeout=timeout)
    return {"exit_code": r.returncode, "output": r.stdout + r.stderr}

  async def cread(self, path):
    try:
      return pathlib.Path(path).read_bytes()
    except OSError:
      return None

  async def book(self, role, usage):
    self.booked += 1

  def emit(self, event, **fields):
    self.events.append((event, fields))


def fake_model(monkeypatch, answer=lambda prompt: "S" * 10_000):
  prompts = []

  async def create(**kw):
    assert kw["reasoning_effort"] == "high"  # the survey reasons like the other roles
    prompt = kw["messages"][0]["content"]
    prompts.append(prompt)
    msg = types.SimpleNamespace(content=answer(prompt))
    return types.SimpleNamespace(usage=None, choices=[types.SimpleNamespace(message=msg)])

  # survey.agent: other tests re-import `agent`, so patch the module survey uses
  monkeypatch.setattr(survey.agent, "_client", types.SimpleNamespace(
      chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create))))
  return prompts


def test_limit_is_strictly_smaller_than_the_file():
  for size in (2, 3, 233, 5000, 10**6):
    assert survey.limit(size) < size
  assert len(survey.fit("x" * 500, 233)) <= survey.limit(233)
  assert survey.fit("short", 5000) == "short"


def test_every_file_read_once_and_summarized(tmp_path, monkeypatch):
  work = tmp_path / "project"
  (work / "docs").mkdir(parents=True)
  (work / "docs" / "criteria.md").write_text("wind speed V = 115 mph\n" * 20)
  (work / "table.csv").write_text("a,b\n1,2\n")
  (work / "empty.txt").write_text("")  # no content: nothing to summarize
  big = "".join(f"line {i:06d} value {i * 3}\n" for i in range(9000))  # > 3 chunks
  (work / "library.txt").write_text(big)
  prompts = fake_model(monkeypatch)
  rt = Rt(work, tmp_path / "rd")
  text = asyncio.run(survey.Survey(rt, str(HERE / "extract.py")).run(time.monotonic() + 120))

  sizes = {p: p.stat().st_size for p in work.rglob("*") if p.is_file() and p.stat().st_size}
  for path, size in sizes.items():
    block = text.split(f"## {path}\n")[1].split("\n## ")[0]
    header, summary = block.split("\n", 1)
    assert header.startswith(f"{size} bytes")
    assert len(summary.strip()) < size  # strictly smaller than the file
  assert "empty.txt" not in text
  # the long file was read completely: every line reached the model, in parallel parts + merge
  parts = len(survey.chunks(big))
  assert f"read in {parts} parts" in text and parts >= 3
  seen = "".join(p for p in prompts if "library.txt" in p)
  assert all(f"line {i:06d}" in seen for i in range(0, 9000, 997))
  assert sum("These are summaries of consecutive parts" in p for p in prompts) == 1
  ends = [f for e, f in rt.events if e == "survey_end"]
  assert ends == [{"files": 3, "summarized": 3, "missing": 0}]


def test_unfinished_files_are_listed_at_the_safety_limit(tmp_path, monkeypatch):
  work = tmp_path / "project"
  work.mkdir()
  (work / "a.txt").write_text("alpha " * 100)

  async def slow(**kw):
    await asyncio.sleep(5)

  monkeypatch.setattr(survey.agent, "_client", types.SimpleNamespace(
      chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=slow))))
  monkeypatch.setattr(survey.asyncio, "wait", _short_wait(asyncio.wait))
  rt = Rt(work, tmp_path / "rd")
  text = asyncio.run(survey.Survey(rt, str(HERE / "extract.py")).run(time.monotonic()))
  assert "NOT summarized" in text


def _short_wait(wait):
  async def short(jobs, timeout=None):
    return await wait(jobs, timeout=0.5)
  return short
