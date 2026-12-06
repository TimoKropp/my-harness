"""The scenario runner (container side) and the Scenarios tool, without model calls."""

import asyncio
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "tests"))

import scenarios as SC  # noqa: E402
import tools as T  # noqa: E402
from test_tools import FakeSession  # noqa: E402

# a "beam on two supports": load P at position a on span L; the model has a bug for case c3
MODEL = """import json, sys
c = json.load(sys.stdin)
P, a, L = c["P"], c["a"], c["L"]
rb = P * a / L
ra = P - rb if c["id"] != "c3" else (P - rb) / 2   # the bug: half the reaction
print("progress line")
print(json.dumps({"reaction": {"A": ra, "B": rb}, "applied": P}))
"""
SIMPLE = """import json, sys
c = json.load(sys.stdin)
print(json.dumps({"reaction": {"A": c["P"] / 2, "B": c["P"] / 2}}))
"""


def setup(d, reference=True):
  d.mkdir(parents=True, exist_ok=True)
  (d / "model.py").write_text(MODEL)
  (d / "simple.py").write_text(SIMPLE)
  (d / "cases.json").write_text(json.dumps(
      [{"id": f"c{n}", "P": 10.0 * n, "a": 4.0, "L": 10.0} for n in range(1, 5)]))
  spec = {"model": "python3 model.py", "cases": "cases.json",
          "invariants": [{"name": "equilibrium", "kind": "conservation",
                          "expr": "abs(out.reaction.A + out.reaction.B - out.applied) <= 1e-6"},
                         {"name": "B within capacity", "kind": "limit",
                          "expr": "out.reaction.B <= 12"}],
          "agree": [{"output": "reaction", "rel_tol": 0.3}]}
  if reference:
    spec["reference"] = "python3 simple.py"
  (d / "spec.json").write_text(json.dumps(spec))


def test_run_finds_the_bug_and_writes_results(tmp_path):
  d = tmp_path / "sc"
  setup(d)
  text, ok = SC.run(str(d))
  assert not ok
  assert "4/4 cases have results (4 run, 0 cached, 0 errors)" in text
  assert "FAIL equilibrium (conservation) in 1 case(s): c3" in text
  assert "FAIL B within capacity (limit) in 1 case(s): c4" in text  # B = 0.4 * 40 = 16 > 12
  assert "FAIL agree:reaction (agree) in 1 case(s): c3" in text  # A = 9 vs simple 15
  assert "A: model 9 vs reference 15 (-40%)" in text
  results = json.loads((d / "results.json").read_text())
  assert results["c2"]["outputs"]["reaction"]["B"] == 8.0
  gov = json.loads((d / "governing.json").read_text())
  assert gov["reaction"]["A"]["case"] == "c4"
  assert (d / "results.csv").read_text().splitlines()[0] == "case,output,key,value,reference"


def test_cache_and_staleness(tmp_path):
  d = tmp_path / "sc"
  setup(d)
  SC.run(str(d))
  text, _ = SC.run(str(d))
  assert "(0 run, 4 cached" in text
  assert not any("stale" in p for p in SC.status(str(d))["problems"])
  (d / "model.py").write_text(MODEL.replace("/ 2   #", "/ 1   #"))  # fix the bug
  st = SC.status(str(d))
  assert any("stale" in p for p in st["problems"])
  text, _ = SC.run(str(d))
  assert "(4 run, 0 cached" in text and "equilibrium" not in text and "agree" not in text


def test_warnings_without_reference_and_spec_errors(tmp_path):
  d = tmp_path / "sc"
  setup(d, reference=False)
  text, _ = SC.run(str(d))
  assert "WARNING: no reference method" in text
  assert any("no reference method" in p for p in SC.status(str(d))["problems"])
  (d / "spec.json").write_text("{not json")
  out = subprocess.run([sys.executable, str(HERE / "scenarios.py"), "run", str(d)],
                       capture_output=True, text=True)
  assert out.returncode == 2 and "spec error" in out.stdout


def test_model_errors_are_reported(tmp_path):
  d = tmp_path / "sc"
  setup(d)
  (d / "model.py").write_text("raise SystemExit('boom')\n")
  text, ok = SC.run(str(d))
  assert not ok and "ERROR c1" in text and "boom" in text


def test_scenarios_tool(tmp_path, monkeypatch):
  d = tmp_path / "scen"
  setup(d)
  monkeypatch.setattr(T, "SCENARIOS", str(HERE / "scenarios.py"))
  monkeypatch.setattr(T, "SCENARIO_DIR", str(d))
  t = T.Tools(FakeSession(tmp_path))
  out = asyncio.run(t.run("Scenarios", {"action": "run"}))
  assert "FAIL equilibrium" in out
  one = asyncio.run(t.run("Scenarios", {"action": "case", "id": "c3"}))
  assert '"equilibrium"' in one and '"ok": false' in one
  assert "must be run" in asyncio.run(t.run("Scenarios", {"action": "delete"}))
