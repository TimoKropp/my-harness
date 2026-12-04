"""Budget: measured, never aborted; would_abort rules; unit_checker cost separate."""

from lab.budget import Ledger, cost_of
from lab.trace import CONTEXT, Tracer, set_context

PRICES = {"p_in": 1e-6, "p_cache": 1e-7, "p_out": 1e-5}
PRIOR = {"margin": 1.3, "abort_over_budget": 2.0, "forecast_after_share": 0.5,
         "forecast_over_budget": 1.5, "default": {"expected_cost_usd": 0.01, "expected_time_sec": 100},
         "by_discipline": {}}


class Clock:
  t = 0.0

  def __call__(self):
    return self.t


def test_cost_formula():
  # 1000 in (800 cached): 200*1e-6 + 800*1e-7 + 100*1e-5 = 0.0002 + 0.00008 + 0.001
  assert abs(cost_of(PRICES, 200, 800, 100) - 0.00128) < 1e-12
  assert cost_of(None, 1, 1, 1) is None


def test_would_abort_over_spend_and_forecast():
  tr, clk = Tracer(echo=False), Clock()
  led = Ledger("m", tr, PRICES, PRIOR, clock=clk)
  token = set_context(experiment="E1", role="scientist")
  led.start("E1", "structural")  # budget 0.013 USD, time 100 s
  clk.t = 10
  led.record(1000, 1000, 0)  # 0.001 + 0.01 = 0.011 -> under 2x budget, early
  assert not led.exp["E1"]["would_abort"]
  clk.t = 60  # 60 % of time; burn 0.011/60 -> forecast 0.011 + 0.00018*40 = 0.0183 < 1.5*0.013?
  led.record(0, 0, 0)
  # 1.5 * 0.013 = 0.0195 -> no flag yet
  assert not led.exp["E1"]["would_abort"]
  led.record(1000, 1000, 0)  # spent 0.022; forecast 0.022 + 0.022/60*40 = 0.0367 > 0.0195
  assert led.exp["E1"]["would_abort"]
  assert sum(1 for e in tr.events if e["event"] == "budget_would_abort") == 1
  CONTEXT.reset(token)


def test_unit_checker_cost_separate():
  tr = Tracer(echo=False)
  led = Ledger("m", tr, PRICES, PRIOR)
  t1 = set_context(experiment="E1", role="scientist")
  led.start("E1", "civil")
  led.record(1000, 0, 0)
  t2 = set_context(role="unit_checker")
  led.record(2000, 0, 0)
  CONTEXT.reset(t2)
  CONTEXT.reset(t1)
  roles = led.summary()["by_role"]
  assert abs(roles["unit_checker"]["cost"] - 0.002) < 1e-12
  assert abs(roles["scientist"]["cost"] - 0.001) < 1e-12
