"""Budget nur messen, nie abbrechen.

cost = input_uncached*p_in + input_cached*p_cache + output*p_out
budget_i = erwartete Kosten (Prior) * margin
prognose = verbraucht + burn_rate * (zeit_i - vergangene_zeit)
budget_would_abort, wenn verbraucht > abort_over_budget*budget_i oder
(vergangene_zeit >= forecast_after_share*zeit_i und prognose > forecast_over_budget*budget_i).
UNIT_CHECKER-Kosten werden pro Experiment separat ausgewiesen.
"""

import json
import pathlib
import time

from lab.trace import CONTEXT, NA

CONFIG = pathlib.Path(__file__).resolve().parent.parent / "config"


def load_prices(model, path=None):
  data = json.loads((pathlib.Path(path) if path else CONFIG / "prices.json").read_text())
  return data.get(model)


def load_prior(path=None):
  return json.loads((pathlib.Path(path) if path else CONFIG / "budget_prior.json").read_text())


def cost_of(prices, uncached, cached, output):
  if not prices:
    return None
  return uncached * prices["p_in"] + cached * prices["p_cache"] + output * prices["p_out"]


class Ledger:
  """Token and cost totals per experiment and role, plus would-abort flags."""

  def __init__(self, model, tracer, prices=None, prior=None, clock=time.monotonic):
    self.model = model
    self.tracer = tracer
    self.prices = prices if prices is not None else load_prices(model)
    self.prior = prior or load_prior()
    self.clock = clock
    self.exp = {}  # id -> dict
    self.total = {"input": 0, "cached": 0, "output": 0, "cost": 0.0 if self.prices else None}
    if not self.prices:
      tracer.emit("budget_forecast", None, note=f"no prices configured for {model}; costs n/a")

  def start(self, exp_id, discipline):
    p = {**self.prior["default"], **self.prior.get("by_discipline", {}).get(discipline, {})}
    self.exp[exp_id] = {"start": self.clock(), "budget": p["expected_cost_usd"] * self.prior["margin"],
                        "time": p["expected_time_sec"], "cost": 0.0, "by_role": {},
                        "would_abort": False, "calls": 0}

  def record(self, prompt_tokens, completion_tokens, cached_tokens):
    ctx = CONTEXT.get()
    uncached = max(0, prompt_tokens - cached_tokens)
    cost = cost_of(self.prices, uncached, cached_tokens, completion_tokens)
    self.total["input"] += prompt_tokens
    self.total["cached"] += cached_tokens
    self.total["output"] += completion_tokens
    if cost is not None:
      self.total["cost"] += cost
    role, exp_id = ctx.get("role", NA), ctx.get("experiment", NA)
    e = self.exp.get(exp_id)
    if e is None:
      return cost
    r = e["by_role"].setdefault(role, {"input": 0, "cached": 0, "output": 0, "cost": 0.0})
    r["input"] += prompt_tokens
    r["cached"] += cached_tokens
    r["output"] += completion_tokens
    e["calls"] += 1
    if cost is None:
      r["cost"] = None
      return None
    r["cost"] = (r["cost"] or 0.0) + cost
    e["cost"] += cost
    self._forecast(exp_id, e)
    return cost

  def _forecast(self, exp_id, e):
    elapsed = max(1e-6, self.clock() - e["start"])
    burn = e["cost"] / elapsed
    forecast = e["cost"] + burn * max(0.0, e["time"] - elapsed)
    pr = self.prior
    reason = None
    if e["cost"] > pr["abort_over_budget"] * e["budget"]:
      reason = "spent > %.1f x budget" % pr["abort_over_budget"]
    elif elapsed >= pr["forecast_after_share"] * e["time"] and \
        forecast > pr["forecast_over_budget"] * e["budget"]:
      reason = "forecast > %.1f x budget after %.0f%% of time" % (
          pr["forecast_over_budget"], 100 * pr["forecast_after_share"])
    if e["calls"] % 5 == 0 or reason:
      self.tracer.emit("budget_forecast", None, spent_usd=round(e["cost"], 6),
                       budget_usd=round(e["budget"], 6), forecast_usd=round(forecast, 6),
                       elapsed_sec=round(elapsed, 1), time_budget_sec=e["time"])
    if reason and not e["would_abort"]:
      e["would_abort"] = True
      e["would_abort_reason"] = reason
      self.tracer.emit("budget_would_abort", None, reason=reason, spent_usd=round(e["cost"], 6),
                       budget_usd=round(e["budget"], 6), forecast_usd=round(forecast, 6),
                       elapsed_sec=round(elapsed, 1))

  def summary(self):
    by_role = {}
    for e in self.exp.values():
      for role, r in e["by_role"].items():
        acc = by_role.setdefault(role, {"input": 0, "cached": 0, "output": 0, "cost": 0.0})
        for k in ("input", "cached", "output"):
          acc[k] += r[k]
        acc["cost"] = None if (acc["cost"] is None or r["cost"] is None) else acc["cost"] + r["cost"]
    return {"model": self.model, "prices": self.prices or NA, "total": self.total,
            "by_role": by_role,
            "experiments": {k: {kk: vv for kk, vv in v.items() if kk != "start"}
                            for k, v in self.exp.items()}}
