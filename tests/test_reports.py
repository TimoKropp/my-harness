"""failure_report and record_run trace extraction on a synthetic eval run."""

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))

import failure_report  # noqa: E402
import record_run  # noqa: E402


def ev(event, cat=None, exp="E1", disc="structural", role="scientist", **d):
  return {"time": "t", "task": "s", "discipline": disc, "experiment": exp, "role": role,
          "event": event, "category": cat, "details": d}


def fake_run(tmp_path):
  run = tmp_path / "lab-v1-run"
  trial = run / "attempt1/jobs/dev/wind__x"
  (trial / "agent").mkdir(parents=True)
  events = [
      ev("experiment_start"),
      ev("check_fail", "source_not_found", id="V", reason="quote not found"),
      ev("check_fail", "source_not_found", id="Kd", reason="quote not found"),
      ev("gate_reject", "unverified_input", ids=["W"]),
      ev("check_warn", "out_of_range", id="F"),
      ev("model_call", cost_usd=0.03),
      ev("model_call", role="unit_checker", cost_usd=0.01),
      ev("budget_would_abort", reason="spent > 2.0 x budget"),
      ev("experiment_end", status="confirmed", in_hypothesis=False),
      ev("verifier_gap", "verifier_gap_format", exp="_verifier", disc="general", role="verifier"),
  ]
  (trial / "agent/serve.log").write_text("listening on 8765\n" + "\n".join(
      "TRACE " + json.dumps(e) for e in events) + "\n")
  (run / "results.json").write_text(json.dumps({
      "submission": "lab-v1", "model": "google-cloud/gemini-3.8-flash", "score": 0.3,
      "date": "2026-12-05T00:00:00Z", "tasks": [
          {"id": "wind-diaphragm-shear", "score": 0.3, "measured": True, "status": "ok",
           "seconds": 100, "trial": "attempt1/jobs/dev/wind__x",
           "tokens": {"input": 1, "cache": 0, "output": 1}}]}))
  return run


def test_extract_and_report(tmp_path):
  run = fake_run(tmp_path)
  dest = tmp_path / "runs" / "r1"
  dest.mkdir(parents=True)
  (dest / "results.json").write_text((run / "results.json").read_text())
  assert record_run.extract_traces(run, dest) == 10
  r = failure_report.write(dest)
  assert r["failures_by_experiment_discipline"]["structural"] == {
      "source_not_found": 2, "unverified_input": 1}
  assert r["warnings"] == 1  # range warning is not a failure
  assert r["top_failure"]["structural"] == "source_not_found"
  assert r["domain_scores"]["structural"] == 0.3
  assert r["domain_scores"]["civil"] == "n/a"
  assert len(r["would_abort"]) == 1 and r["would_abort"][0]["in_hypothesis"] is False
  assert abs(r["unit_checker_share"] - 0.25) < 1e-12
  md = (dest / "failures.md").read_text()
  assert "## (a)" in md and "## (e)" in md and "25.0 %" in md
  assert "traces/wind-diaphragm-shear.jsonl:2" in md
