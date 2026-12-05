"""val_score with hard-limit checks gating the score (no model calls)."""

import math
import os
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.setdefault("MODEL_NAME", "m")

RUBRIC = [{"id": "R1", "weight": 3, "kind": "deliverable", "text": "zip exists"},
          {"id": "R2", "weight": 3, "kind": "check", "text": "drift <= 0.55 in"},
          {"id": "R3", "weight": 3, "kind": "check", "text": "cost <= $310k"},
          {"id": "R4", "weight": 1, "kind": "value", "text": "shears reported"}]


@pytest.fixture()
def serve(monkeypatch):
  monkeypatch.syspath_prepend(str(pathlib.Path(__file__).resolve().parents[1]))
  sys.modules.pop("serve", None)
  import serve as mod
  return mod


def test_all_checks_pass_pays_the_full_score(serve):
  scores = {"R1": 1, "R2": 0, "R3": 0, "R4": 0.5}  # check items are scored by code, not here
  checks = {"R2": {"value": 0.41, "limit": 0.55, "pass": True, "margin": 0.25},
            "R3": {"value": 290, "limit": 310, "pass": True, "margin": 0.06}}
  val, mean, failed, g, o = serve.val_score(RUBRIC, scores, checks, 0.6)
  assert failed == [] and g == o == 1.0
  assert val == pytest.approx(mean) == pytest.approx(9.5 / 10)


def test_soft_gate_pays_for_getting_closer(serve):
  scores = {"R1": 1, "R4": 1}
  def val_at(margin):
    checks = {"R2": {"pass": False, "margin": margin}, "R3": {"pass": True, "margin": 0.1}}
    return serve.val_score(RUBRIC, scores, checks, 0.6)
  far, near, tiny = val_at(-0.5), val_at(-0.1), val_at(-0.01)
  assert far[0] < near[0] < tiny[0] < 1.0  # strictly better as the violation shrinks
  assert near[3] == pytest.approx(math.sqrt(math.exp(-1)))  # G: geometric mean of 0.37 and 1
  assert near[2] == ["R2"]


def test_check_without_computed_verdict_fails(serve):
  val, _, failed, g, _ = serve.val_score(RUBRIC, {"R1": 1, "R2": 1, "R3": 1, "R4": 1}, {}, 0.6)
  assert failed == ["R2", "R3"] and g == pytest.approx(math.exp(-5))  # as if 50 % over
  assert serve.check_passed("R2", 0.2, {"R2": {"pass": "true"}})  # the computed verdict wins


def test_objective_scales_the_gated_share(serve):
  rubric = RUBRIC + [{"id": "R5", "weight": 3, "kind": "objective", "text": "installed cost"}]
  scores = {"R1": 1, "R4": 1}
  ok = {"R2": {"pass": True, "margin": 0.1}, "R3": {"pass": True, "margin": 0.1}}
  cheap = serve.objective_verdict({"value": 180000, "target": 171415, "sense": "min"})
  dear = serve.objective_verdict({"value": 234363, "target": 171415, "sense": "min"})
  assert dear["o"] == pytest.approx(0.7314, abs=1e-4)  # run 5's grader O_raw
  v_cheap = serve.val_score(rubric, scores, {**ok, "R5": cheap}, 0.6)
  v_dear = serve.val_score(rubric, scores, {**ok, "R5": dear}, 0.6)
  assert v_cheap[0] > v_dear[0] and v_dear[4] == dear["o"]
  assert serve.val_score(rubric, scores, ok, 0.6)[4] == 0.0  # objective not computed
  assert serve.objective_verdict({"value": 5, "target": 10, "sense": "max"})["o"] == 0.5
  assert "error" in serve.objective_verdict({"value": 0, "target": 1})


def test_check_verdict_from_numbers(serve):
  v = serve.check_verdict({"value": 0.41, "limit": 0.55, "sense": "<="})
  assert v["pass"] and v["margin"] == pytest.approx(0.2545, abs=1e-3)
  v = serve.check_verdict({"value": 0.66, "limit": 0.55})  # sense defaults to <=
  assert not v["pass"] and v["margin"] == pytest.approx(-0.2)
  assert serve.check_verdict({"value": 12, "limit": 10, "sense": ">="})["pass"]
  assert not serve.check_verdict({"value": "0.4 in", "limit": 0.55})["pass"]  # not a number
  assert "error" in serve.check_verdict({"value": 1})


def test_rubric_without_checks_is_the_plain_mean(serve):
  plain = [i for i in RUBRIC if i["kind"] != "check"]
  val, mean, failed, _, _ = serve.val_score(plain, {"R1": 1, "R4": 0}, {}, 0.6)
  assert failed == [] and val == mean == pytest.approx(0.75)


def test_tie_keeps_the_state_with_more_deliverables(serve):
  assert serve.is_better(0.0, 0, None, 0)  # first iteration: always kept
  assert serve.is_better(0.0, 1, 0.0, 0)  # tie at 0, but the package now exists
  assert serve.is_better(1.0, 1, 1.0, 1)  # plain tie: the newer attempt (more feedback)
  assert not serve.is_better(1.0, 0, 1.0, 1)  # tie with fewer deliverables: keep the old
  assert not serve.is_better(0.2, 5, 0.3, 0)  # a lower score is never kept
  assert serve.is_better(0.31, 0, 0.3, 5)
  assert not serve.is_better(0.303, 0, 0.3, 5, eps=0.005)  # within noise, fewer deliverables
  assert serve.is_better(0.303, 5, 0.3, 5, eps=0.005)  # within noise: tie, the newer one
  assert serve.is_better(0.306, 0, 0.3, 5, eps=0.005)


def test_unparsed_evaluation_does_not_discard_a_first_attempt():
  from serve import keep_decision
  assert keep_decision(False, 0.0, 1, None, 0)          # no best yet: keep
  assert keep_decision(False, 0.0, 2, 0.5, 1)           # more deliverables: keep
  assert not keep_decision(False, 0.0, 1, 0.5, 1)       # otherwise: discard
  assert keep_decision(True, 0.6, 1, 0.5, 1) and not keep_decision(True, 0.4, 1, 0.5, 1)
