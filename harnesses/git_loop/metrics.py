"""Metrics as JSONL and the cost ledger.

Every event goes to <run dir>/metrics.jsonl and, as a line `GITLOOP {json}`,
to stdout (the serve log), so a run can be analysed from the serve log alone.
Costs are list-price costs computed from token counts and data/prices.json;
a model without a price has cost None (n/a).
"""

import collections
import json
import pathlib
import sys
import time

PRICES = pathlib.Path(__file__).resolve().parent / "data" / "prices.json"
PREFIX = "GITLOOP "
BUNDLE_PREFIX = "GITLOOP_BUNDLE "


def load_prices(path=PRICES):
  try:
    return {k: v for k, v in json.loads(pathlib.Path(path).read_text()).items()
            if not k.startswith("_")}
  except (OSError, ValueError):
    return {}


class Ledger:
  """Tokens and list-price cost per role."""

  def __init__(self, prices=None):
    self.prices = load_prices() if prices is None else prices
    self.tokens = collections.defaultdict(lambda: {"input": 0, "cache": 0, "output": 0, "calls": 0})
    self.cost = collections.defaultdict(float)
    self.cost_known = True

  def price(self, model):
    return self.prices.get(model.split("/")[-1])

  def add(self, role, model, inp, out, cache):
    t = self.tokens[role]
    t["input"] += inp
    t["output"] += out
    t["cache"] += cache
    t["calls"] += 1
    p = self.price(model)
    if p is None:
      self.cost_known = False
      return None
    c = (inp - cache) * p["p_in"] + cache * p["p_cache"] + out * p["p_out"]
    self.cost[role] += c
    return c

  def total(self):
    return sum(self.cost.values()) if self.cost_known else None

  def over(self, budget):
    total = self.total()
    return total is not None and budget is not None and total >= budget

  def summary(self):
    return {"tokens": dict(self.tokens),
            "cost_usd": dict(self.cost) if self.cost_known else "n/a",
            "cost_total_usd": self.total() if self.cost_known else "n/a"}


class Metrics:
  def __init__(self, path, stream=None):
    self.path = pathlib.Path(path)
    self.path.parent.mkdir(parents=True, exist_ok=True)
    self.t0 = time.monotonic()
    self.stream = sys.stdout if stream is None else stream
    self.context = {}  # phase, iteration: added to every event

  def emit(self, event, **fields):
    rec = {"t": round(time.monotonic() - self.t0, 2), "event": event, **self.context, **fields}
    line = json.dumps(rec, ensure_ascii=False, default=str)
    with self.path.open("a") as f:
      f.write(line + "\n")
    print(PREFIX + line, file=self.stream, flush=True)
    return rec

  def emit_bundle(self, data, chunk=256 * 1024):
    """Writes a git bundle into the serve log as base64 chunks."""
    import base64
    b64 = base64.b64encode(data).decode()
    parts = [b64[i:i + chunk] for i in range(0, len(b64), chunk)] or [""]
    for i, p in enumerate(parts):
      print(f"{BUNDLE_PREFIX}{i + 1}/{len(parts)} {p}", file=self.stream, flush=True)
    return len(parts)


def read_jsonl(path):
  out = []
  for line in pathlib.Path(path).read_text().splitlines():
    if line.startswith(PREFIX):
      line = line[len(PREFIX):]
    try:
      out.append(json.loads(line))
    except ValueError:
      continue
  return out
