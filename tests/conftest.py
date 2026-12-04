import asyncio
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from lab.registry import Registry  # noqa: E402
from lab.trace import Tracer  # noqa: E402


class FakeReader:
  """Project files as plain text: {file: text}."""

  def __init__(self, files):
    self.files = files

  async def text(self, file, page=None):
    return self.files.get(file)


class FakeChecker:
  """UNIT_CHECKER stand-in: answers from `truth` {item id: answer dict}.

  Records every request so tests can assert the value was not sent.
  """

  def __init__(self, truth=None):
    self.truth = truth or {}
    self.requests = []

  async def __call__(self, request):
    self.requests.append(request)
    out = []
    for item in request["items"]:
      key = item["id"]
      ans = self.truth.get(key, {"found": False, "reason": "not in fake truth"})
      out.append({"id": key, **ans})
    return {"items": out}


def run(coro):
  return asyncio.run(coro)


@pytest.fixture
def make_registry(tmp_path):
  def make(files, truth=None):
    checker = FakeChecker(truth)
    tracer = Tracer(task="test", path=tmp_path / "trace.jsonl", echo=False)
    reg = Registry(tmp_path / "register.json", FakeReader(files), checker, tracer)
    return reg, checker, tracer
  return make
