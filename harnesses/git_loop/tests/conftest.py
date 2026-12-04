"""Fake task container (local bash in a temp folder) and a scripted fake model."""

import json
import pathlib
import re
import subprocess
import sys
import time
import types

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from harnesses.git_loop import llm  # noqa: E402


class FakeSession:
  def __init__(self, root, instruction):
    self.root = pathlib.Path(root)
    self.workdir = str(self.root / "work")
    pathlib.Path(self.workdir).mkdir(parents=True, exist_ok=True)
    self.instruction = instruction
    self.final_message = ""
    self.logs, self.usages = [], []
    self.deadline = time.monotonic() + 6 * 3600

  def time_left(self):
    return self.deadline - time.monotonic()

  async def exec(self, command, timeout_sec=120):
    r = subprocess.run(["bash", "-c", command], cwd=self.workdir, capture_output=True,
                       text=True, timeout=timeout_sec)
    return {"exit_code": r.returncode, "output": r.stdout + r.stderr}

  async def read_file(self, path):
    p = pathlib.Path(path if path.startswith("/") else f"{self.workdir}/{path}")
    return p.read_bytes()

  async def write_file(self, path, content, append=False):
    p = pathlib.Path(path if path.startswith("/") else f"{self.workdir}/{path}")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content if isinstance(content, bytes) else content.encode())
    return p.stat().st_size

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, model, i, o, c):
    self.usages.append((model, i, o, c))


class Msg:
  def __init__(self, content=None, tool_calls=None):
    self.content, self.tool_calls = content, tool_calls

  def model_dump(self, exclude_none=True):
    d = {"role": "assistant"}
    if self.content is not None:
      d["content"] = self.content
    if self.tool_calls:
      d["tool_calls"] = json.loads(json.dumps(self.tool_calls))
    return d


_n = [0]


def call(name, /, **args):
  _n[0] += 1
  return {"id": f"c{_n[0]}", "type": "function",
          "function": {"name": name, "arguments": json.dumps(args)}}


def reply(content=None, tool_calls=None):
  usage = types.SimpleNamespace(prompt_tokens=1000, completion_tokens=100,
                                prompt_tokens_details=types.SimpleNamespace(cached_tokens=500))
  return types.SimpleNamespace(usage=usage, choices=[types.SimpleNamespace(
      message=Msg(content, tool_calls), finish_reason="stop")])


ROLE_PREFIX = {
    "You write the specification": "spec",
    "You review the specification": "spec_review",
    "You write the evaluation": "eval",
    "You are an expert engineer. You solve": "worker",
    "You are an expert engineer refining": "refiner",
    "You attack": "critic",
    "You grade": "judge",
}


def role_of(system):
  for k, v in ROLE_PREFIX.items():
    if system.startswith(k):
      return v
  raise AssertionError(system[:80])


class FakeModel:
  """Calls script(role, label, step, messages) -> reply; records the roles called."""

  def __init__(self, script):
    self.script = script
    self.calls = []
    self.chat = types.SimpleNamespace(completions=self)

  async def create(self, **kw):
    msgs = kw["messages"]
    role = role_of(msgs[0]["content"])
    m = re.search(r"candidate (\w+)\.", msgs[1]["content"]) or re.search(r"/(\w+)/out", msgs[0]["content"])
    label = m.group(1) if m else ""
    step = sum(1 for x in msgs if x["role"] == "tool")
    self.calls.append((role, label, step, kw["model"]))
    return self.script(role, label, step, msgs)


@pytest.fixture
def fake_model(monkeypatch):
  def install(script):
    fm = FakeModel(script)
    monkeypatch.setattr(llm, "_client", fm)
    return fm
  return install


@pytest.fixture
def env(tmp_path):
  return {"MODEL_NAME": "gemini-3.8-flash", "HOME": str(tmp_path / "home"),
          "GITLOOP_WORK_ROOT": str(tmp_path / "root"),
          "GITLOOP_ARTIFACT_DIR": str(tmp_path / "artifacts")}
