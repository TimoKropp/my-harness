"""val_score with hard-limit checks gating the score (no model calls)."""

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
  scores = {"R1": 1, "R2": 1, "R3": 1, "R4": 0.5}
  checks = {"R2": {"value": "0.41 in", "limit": "<= 0.55 in", "pass": True},
            "R3": {"value": "$290k", "limit": "<= $310k", "pass": True}}
  val, mean, failed = serve.val_score(RUBRIC, scores, checks, 0.6)
  assert failed == [] and val == pytest.approx(mean) == pytest.approx(9.5 / 10)


def test_one_failed_check_loses_the_gated_share(serve):
  scores = {"R1": 1, "R2": 0.9, "R3": 1, "R4": 1}  # a lenient 0.9 on a failed limit
  checks = {"R2": {"value": "0.71 in", "limit": "<= 0.55 in", "pass": False}, "R3": {"pass": True}}
  val, mean, failed = serve.val_score(RUBRIC, scores, checks, 0.6)
  assert failed == ["R2"]
  assert mean == pytest.approx(9.7 / 10) and val == pytest.approx(0.4 * mean)


def test_check_without_computed_verdict_fails(serve):
  val, _, failed = serve.val_score(RUBRIC, {"R1": 1, "R2": 1, "R3": 1, "R4": 1}, {}, 0.6)
  assert failed == ["R2", "R3"]  # a full score from the evaluator is not enough
  assert serve.check_passed("R2", 0.2, {"R2": {"pass": "true"}})  # the computed verdict wins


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
  val, mean, failed = serve.val_score(plain, {"R1": 1, "R4": 0}, {}, 0.6)
  assert failed == [] and val == mean == pytest.approx(0.75)


def test_tie_keeps_the_state_with_more_deliverables(serve):
  assert serve.is_better(0.0, 0, None, 0)  # first iteration: always kept
  assert serve.is_better(0.0, 1, 0.0, 0)  # tie at 0, but the package now exists
  assert serve.is_better(1.0, 1, 1.0, 1)  # plain tie: the newer attempt (more feedback)
  assert not serve.is_better(1.0, 0, 1.0, 1)  # tie with fewer deliverables: keep the old
  assert not serve.is_better(0.2, 5, 0.3, 0)  # a lower score is never kept
  assert serve.is_better(0.31, 0, 0.3, 5)


def test_unparsed_evaluation_does_not_discard_a_first_attempt():
  from serve import keep_decision
  assert keep_decision(False, 0.0, 1, None, 0)          # no best yet: keep
  assert keep_decision(False, 0.0, 2, 0.5, 1)           # more deliverables: keep
  assert not keep_decision(False, 0.0, 1, 0.5, 1)       # otherwise: discard
  assert keep_decision(True, 0.6, 1, 0.5, 1) and not keep_decision(True, 0.4, 1, 0.5, 1)
